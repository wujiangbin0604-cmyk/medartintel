"""Stage-isolated structured provider with auditable validation/recovery and bounded budgets."""
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
import httpx
from pydantic import BaseModel
from ..common import ARTIFACTS, ROOT, read, write
from .contracts import Stage, STAGE_SCHEMAS, TaskSchema, ActionSchema, ReportSchema, allowed_action_schema
from .api_budget import APIBudgetManager, BudgetExceeded
from .evidence_facts import FactRegistry

def load_environment():
    path=ROOT/'.env'
    if path.is_file():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                key,value=line.split('=',1)
                if key.startswith('ECG_LLM_'):os.environ.setdefault(key.strip(),value.strip())

PROMPTS={
 Stage.TASK_PARSING:'Parse the current ECG task; do not infer diagnoses. requested_budget is null unless explicitly requested. Output TaskSchema only.',
 Stage.MULTI_TURN_UPDATE:'Update only the current task goal using the matching previous heartbeat state. Output TaskSchema only.',
 Stage.ACTION_SELECTION:'Choose exactly one action from the CURRENT available_actions and current ActionSchema. Each acquired tool is unavailable for repeat calls. The original task may request a tool that is ALREADY acquired: inspect already_executed_tools and unmet_tools before choosing. When evidence goals are satisfied, choose an allowed terminal action or a different useful tool; never repeat an unavailable tool. Output ActionSchema only.',
 Stage.EVIDENCE_SUMMARIZATION:'Summarize only acquired task-local facts. Every numeric claim requires fact_id, evidence_id, value and matching unit. Output ReportSchema.',
 Stage.REPORT_GENERATION:'Generate ReportSchema only. Select at least one supplied numeric fact when facts exist. Copy fact_id, evidence_id, value and unit exactly. No clinical diagnosis. Keep summary concise and omit numbers there; backend renders numeric claims. Never return a TaskSchema or raw execution report.',
}
OUTPUT_TOKENS={Stage.TASK_PARSING:768,Stage.MULTI_TURN_UPDATE:768,Stage.ACTION_SELECTION:128,
               Stage.EVIDENCE_SUMMARIZATION:1536,Stage.REPORT_GENERATION:2048}

class StructuredOutputError(ValueError):pass

def compact_context(context):
    """Past states are data, never prior assistant few-shot messages."""
    records=[]
    for item in (context or [])[-4:]:
        if not isinstance(item,dict):continue
        state=item.get('state',item)
        if 'content' in state:
            try:state=json.loads(str(state['content']))
            except (TypeError,ValueError):continue
        if isinstance(state,dict):
            records.append({k:state[k] for k in ('task_id','heartbeat_id','status','prediction','probabilities',
                'tool_path','evidence','requested_tools','budget','cost') if k in state})
    return records

def build_messages(stage,payload,schema,context=None,error=None,compact=False):
    if stage not in STAGE_SCHEMAS:raise ValueError('Unknown LLM stage')
    if schema.__name__!=STAGE_SCHEMAS[stage].__name__:raise ValueError('Schema does not match LLM stage')
    data=dict(payload)
    previous=compact_context(context)
    if previous:data['previous_valid_states']=previous[-1:] if compact else previous
    if compact:
        # Preserve all required evidence/provenance; only drop optional prose/history.
        data.pop('previous_valid_states',None)
        data.pop('tool_schemas',None)
    if error:data['previous_validation_error']=error[:2500]
    system=PROMPTS[stage]+' Return one complete JSON object. JSON Schema: '+json.dumps(schema.model_json_schema(),ensure_ascii=False)
    if error:system+=' Regenerate the COMPLETE object from the original schema; do not patch fragments.'
    return [{'role':'system','content':system},{'role':'user','content':json.dumps(data,ensure_ascii=False,allow_nan=False)}]

def parse_response(raw,finish_reason,schema):
    if finish_reason!='stop':
        raise StructuredOutputError('finish_reason='+str(finish_reason)+'; response is not a verified complete generation')
    if not raw.strip().startswith('{') or not raw.strip().endswith('}'):
        raise StructuredOutputError('JSON completeness check failed: unclosed or non-object output')
    try:obj=json.loads(raw)
    except json.JSONDecodeError as exc:
        raise StructuredOutputError(f'JSON syntax error at line {exc.lineno} column {exc.colno} char {exc.pos}: {exc.msg}') from exc
    return schema.model_validate(obj).model_dump()

def assemble_stream(lines):
    """Collect the complete SSE stream before parsing; retain usage and finish reason."""
    text=[];finish=None;usage={};done=False;model=None
    for line in lines:
        if not line.startswith('data:'):continue
        data=line[5:].strip()
        if data=='[DONE]':done=True;break
        chunk=json.loads(data)
        model=chunk.get('model',model)
        usage=chunk.get('usage') or usage
        for choice in chunk.get('choices',[]):
            text.append(choice.get('delta',{}).get('content') or '')
            if choice.get('finish_reason') is not None:finish=choice['finish_reason']
    if not done or finish is None:raise StructuredOutputError('Incomplete streamed response')
    return {'model':model,'usage':usage,'choices':[{'finish_reason':finish,'message':{'content':''.join(text)}}]}

class LLMProvider:
    def __init__(self,task_id=None,budget=None,max_attempts=None):
        load_environment()
        self.base=os.getenv('ECG_LLM_BASE_URL','http://127.0.0.1:11434/v1').rstrip('/')
        if not self.base.endswith('/v1') and 'api.deepseek.com' not in self.base:self.base+='/v1'
        self.model=os.getenv('ECG_LLM_MODEL','')
        self.key=os.getenv('ECG_LLM_API_KEY','')
        self.task_id=task_id or uuid4().hex
        self.last_metadata={}
        self.max_attempts=max_attempts or int(os.getenv('ECG_LLM_MAX_ATTEMPTS','3'))
        if not 1<=self.max_attempts<=3:raise ValueError('max_attempts must be between 1 and 3')
        legacy=ARTIFACTS/'llm/usage.json'
        initial=read(legacy).get('requests',0) if legacy.exists() else 0
        self.budget=budget or APIBudgetManager(Path(os.getenv('ECG_LLM_BUDGET_PATH',str(ARTIFACTS/'llm_v3/budget.json'))),
            max_requests=int(os.getenv('ECG_LLM_MAX_REQUESTS','40')),max_tokens=int(os.getenv('ECG_LLM_MAX_TOTAL_TOKENS','200000')),
            initial_requests=initial,
            max_cost=float(os.environ['ECG_LLM_MAX_COST_USD']) if os.getenv('ECG_LLM_MAX_COST_USD') else None,
            deadline=time.time()+float(os.getenv('ECG_LLM_MAX_SECONDS','600')))

    def complete(self,system,payload,schema=None,context=None,stage=None,semantic=None):
        if not self.model:raise RuntimeError('Configure ECG_LLM_MODEL and ECG_LLM_BASE_URL')
        if schema is None:raise ValueError('Structured stage requires an actual Pydantic Schema')
        stage=Stage(stage) if stage else (Stage.TASK_PARSING if schema.__name__=='TaskSchema' else
            Stage.ACTION_SELECTION if schema.__name__=='ActionSchema' else Stage.REPORT_GENERATION)
        records=[];last_error=None
        operation=uuid4().hex
        for attempt in range(1,self.max_attempts+1):
            messages=build_messages(stage,payload,schema,context,last_error,compact=attempt==3)
            # Caller prose is additional instruction, never a replacement for the stage contract.
            if system:messages[0]['content']+='\nCurrent stage constraints: '+system
            max_tokens=int(os.getenv('ECG_LLM_'+stage.value+'_TOKENS',str(OUTPUT_TOKENS[stage])))
            response_format={'type':'json_object'}
            if os.getenv('ECG_LLM_STRUCTURED_OUTPUT')=='json_schema':
                response_format={'type':'json_schema','json_schema':{'name':schema.__name__,'strict':True,'schema':schema.model_json_schema()}}
            request={'model':self.model,'temperature':0,'messages':messages,'response_format':response_format,'max_tokens':max_tokens}
            if 'api.deepseek.com' in self.base:request['thinking']={'type':'disabled'}
            bound=len(json.dumps(messages,ensure_ascii=False).encode('utf-8'))
            rid=self.budget.reserve(bound,max_tokens,{'provider':self.base,'model':self.model,'stage':stage.value,
                'task_id':self.task_id,'operation_id':operation,'attempt':attempt})
            started=time.perf_counter();body={};raw='';finish=None;result=None;error=None;success=False;http_status=None
            json_valid=False;schema_valid=False;semantic_valid=False
            try:
                response=httpx.post(self.base+'/chat/completions',headers={'Authorization':'Bearer '+(self.key or 'ollama')},
                                    json=request,timeout=45.)
                http_status=response.status_code
                if http_status!=200:
                    raw=getattr(response,'text','')
                    raise RuntimeError(f'LLM HTTP {http_status}')
                body=response.json()
                choice=body['choices'][0];raw=choice['message'].get('content') or '';finish=choice.get('finish_reason')
                if finish=='stop':
                    try:json.loads(raw);json_valid=True
                    except (ValueError,TypeError):pass
                result=parse_response(raw,finish,schema);schema_valid=True
                if semantic is not None:result=semantic(result)
                semantic_valid=True;success=True
            except Exception as exc:
                error=f'{type(exc).__name__}: {exc}'
                if self.key:error=error.replace(self.key,'[REDACTED]')
            metadata={'request_id':rid,'operation_id':operation,'requested_model':self.model,'served_model':body.get('model'),
                'provider':self.base,'task_id':self.task_id,'stage':stage.value,'attempt':attempt,'http_status':http_status,
                'latency_ms':1000*(time.perf_counter()-started),'status':'Completed' if success else 'Failed',
                'timestamp':datetime.now(timezone.utc).isoformat(),'usage':body.get('usage') or {},
                'json_valid':json_valid,'schema_valid':schema_valid,'semantic_valid':semantic_valid,
                'finish_reason':finish,'raw_response':raw,'raw_response_chars':len(raw),'error':error,
                'schema_name':schema.__name__,'schema_sha256':hashlib.sha256(json.dumps(schema.model_json_schema(),sort_keys=True).encode()).hexdigest(),
                'request_sha256':hashlib.sha256(json.dumps(request,sort_keys=True).encode()).hexdigest(),'max_output_tokens':max_tokens,
                'estimated_cost_usd':None,'source':'real_api' if 'test.invalid' not in self.base else 'local_mock'}
            if self.key:metadata['raw_response']=metadata['raw_response'].replace(self.key,'[REDACTED]')
            if error and 'char ' in error:metadata['error_position']=error.split('char ',1)[-1].split(':',1)[0]
            self.budget.finish(rid,body.get('usage') or {},metadata['status'],metadata)
            write(ARTIFACTS/'llm_v3/requests'/f'{rid}.json',metadata)
            records.append(metadata)
            self.last_metadata={**metadata,'attempts':records.copy(),'first_attempt_success':success and attempt==1,
                'retry_success':success and attempt>1,'final_success':success}
            if success:return result
            last_error=error
        raise StructuredOutputError(last_error or 'Structured output failed')

    def parse(self,task,context=None):
        return self.complete('',{'task':task},TaskSchema,context,
            stage=Stage.MULTI_TURN_UPDATE if context else Stage.TASK_PARSING)

    def report(self,evidence,context=None,task=None,scope=None,classes=None,registry=None):
        registry=registry or FactRegistry.from_evidence(self.task_id,evidence,scope,classes)
        result=self.complete('',{'task':task,'evidence_registry':registry.export(),'scope':scope},
            ReportSchema,context,stage=Stage.REPORT_GENERATION,semantic=registry.validate)
        return {**result,'provider':self.last_metadata}

    def summarize_evidence(self,registry):
        return self.complete('',{'evidence_registry':registry.export()},ReportSchema,
            stage=Stage.EVIDENCE_SUMMARIZATION,semantic=registry.validate)

class LLMPolicy:
    def __init__(self,task='Analyze this ECG beat',task_id=None,provider=None):
        self.provider=provider or LLMProvider(task_id);self.task=task
    def select(self,obs,mask,info):
        from ..envs.action_registry import NAMES
        allowed=[NAMES[i] for i,legal in enumerate(mask) if legal]
        def legal(result):
            if result['action'] not in allowed:raise ValueError('LLM selected unavailable action')
            return result
        current_schema=allowed_action_schema(allowed)
        result=self.provider.complete('',{'task':self.task,'available_actions':allowed,'state':info,
            'already_executed_tools':list(info.get('evidence',{})),
            'unmet_tools':info.get('analysis_scope',{}).get('unmet_tools',[])},
            current_schema,stage=Stage.ACTION_SELECTION,semantic=legal)
        return NAMES.index(result['action'])

