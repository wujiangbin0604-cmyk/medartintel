"""Bounded real calls, JSON-schema validation, usage and evidence references."""
import hashlib,json,os,threading,time
from datetime import datetime,timezone
from typing import Literal
import httpx
from pydantic import BaseModel,Field,ConfigDict
from ..common import ROOT,ARTIFACTS,read,write


def load_environment():
    path=ROOT/'.env'
    if path.is_file():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                key,value=line.split('=',1)
                if key.startswith('ECG_LLM_'):os.environ.setdefault(key.strip(),value.strip())


class TaskSchema(BaseModel):
    model_config=ConfigDict(extra='forbid')
    task_summary:str=Field(max_length=400)
    intent:Literal['analyze','compare','quality','report']
    requested_tools:list[Literal['RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY']]=Field(default_factory=list,max_length=7)
    requested_budget:float|None=Field(default=None,gt=0,le=2,allow_inf_nan=False)


class ClaimSchema(BaseModel):
    model_config=ConfigDict(extra='forbid')
    evidence_id:str
    value:float=Field(allow_inf_nan=False)


class ReportSchema(BaseModel):
    model_config=ConfigDict(extra='forbid')
    summary:str=Field(max_length=1500)
    claims:list[ClaimSchema]=Field(max_length=20)


class ActionSchema(BaseModel):
    model_config=ConfigDict(extra='forbid')
    action:Literal['RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY','ACCEPT','ABSTAIN']


class LLMProvider:
    _lock=threading.RLock()

    def __init__(self,task_id=None):
        load_environment()
        self.base=os.getenv('ECG_LLM_BASE_URL','http://127.0.0.1:11434/v1').rstrip('/')
        self.model=os.getenv('ECG_LLM_MODEL','');self.key=os.getenv('ECG_LLM_API_KEY','');self.last_metadata={}
        self.task_id=task_id

    def complete(self,system,payload,schema=None,context=None):
        if not self.model:raise RuntimeError('Configure ECG_LLM_MODEL and ECG_LLM_BASE_URL')
        usage_path=ARTIFACTS/'llm/usage.json'
        with self._lock:
            usage=read(usage_path) if usage_path.exists() else {'requests':0,'prompt_tokens':0,'completion_tokens':0,'calls':[]}
            if usage['requests']>=int(os.getenv('ECG_LLM_MAX_REQUESTS','40')):raise RuntimeError('Configured LLM test request budget exhausted')
            usage['requests']+=1;write(usage_path,usage)
        system+=' Return only a JSON object.'
        if schema:system+=' JSON Schema: '+json.dumps(schema.model_json_schema())
        messages=[{'role':'system','content':system}]
        messages.extend({'role':r['role'],'content':str(r['content'])[:2000]} for r in (context or [])[-6:])
        messages.append({'role':'user','content':json.dumps(payload,ensure_ascii=False)})
        request={'model':self.model,'temperature':0,'response_format':{'type':'json_object'},'messages':messages,
                 'max_tokens':int(os.getenv('ECG_LLM_MAX_OUTPUT_TOKENS','512'))}
        if 'api.deepseek.com' in self.base:request['thinking']={'type':'disabled'}
        started=time.perf_counter();body={};status='Failed'
        try:
            response=httpx.post(self.base+'/chat/completions',headers={'Authorization':'Bearer '+(self.key or 'ollama')},json=request,timeout=45.)
            if response.status_code!=200:raise RuntimeError(f'LLM HTTP {response.status_code}')
            body=response.json();result=json.loads(body['choices'][0]['message'].get('content') or '')
            if schema:result=schema.model_validate(result).model_dump()
            status='Completed';return result
        finally:
            metadata={'requested_model':self.model,'served_model':body.get('model'),'latency_ms':1000*(time.perf_counter()-started),
                      'status':status,'usage':body.get('usage',{}),'request_sha256':hashlib.sha256(json.dumps(request,sort_keys=True).encode()).hexdigest(),
                      'timestamp':datetime.now(timezone.utc).isoformat(),'cost_usd':None,'task_id':self.task_id}
            if 'api.deepseek.com' in self.base and self.model=='deepseek-v4-pro':
                tokens=metadata['usage'];hit=int(tokens.get('prompt_cache_hit_tokens',0));prompt=int(tokens.get('prompt_tokens',0))
                metadata['peak_price_estimate_usd']=(hit*.044+max(0,prompt-hit)*1.32+int(tokens.get('completion_tokens',0))*3.96)/1e6
                metadata['price_scope']='Conservative peak list-price estimate; not provider invoice; verified 2026-12-07'
                metadata['price_source']='https://api-docs.deepseek.com/quick_start/pricing/'
            self.last_metadata=metadata
            with self._lock:
                usage=read(usage_path);usage['calls'].append(metadata)
                for key in ('prompt_tokens','completion_tokens'):usage[key]+=int(metadata['usage'].get(key,0))
                write(usage_path,usage)

    def parse(self,task,context=None):
        return self.complete('Parse the ECG task without inferring a diagnosis. requested_budget is null unless the task explicitly states a numeric tool budget. requested_tools contains only requested evidence types. Example JSON: {"task_summary":"analyze this beat","intent":"analyze","requested_tools":[],"requested_budget":null}.',{'task':task},TaskSchema,context)

    def report(self,evidence,context=None,task=None,scope=None,classes=None):
        classes=classes or list('NSVF');predictors={'RUN_CNN','RUN_RF','RUN_LR','RUN_FUSION'}
        facts={f'{a}[{i}]':float(v) for a,values in evidence.items() for i,v in enumerate(values)
            if v is not None and (a not in predictors or i<len(classes))}
        for key in ('budget','cost'):
            if scope and key in scope:facts['TASK_'+key.upper()]=float(scope[key])
        schemas={a:classes for a in predictors}
        schemas.update(ANALYZE_RR=['current_rr_s','previous_rr_s','current_over_previous','current_over_history_median','history_median_s','history_mad_s','relative_change'],
            CHECK_QUALITY=['diff_std_mv','flat_fraction','above_5mv_fraction','variance_mv2'],ANALYZE_MORPHOLOGY=['peak_to_peak_mv','rms_mv','maximum_mv','minimum_mv'])
        result=self.complete('Answer the task using only supplied evidence and execution scope. Cite numeric facts using exact evidence_id and value pairs in claims. Explain abstention and unmet goals honestly. Do not add clinical diagnoses. Example JSON: {"summary":"Evidence acquired.","claims":[]}.',
            {'task':task,'facts':facts,'tool_schemas':schemas,'scope':scope},ReportSchema,context)
        for claim in result['claims']:
            if claim['evidence_id'] not in facts or abs(claim['value']-facts[claim['evidence_id']])>1e-4:raise ValueError('LLM evidence citation or numeric mismatch')
        if facts and not result['claims']:raise ValueError('Report must cite an actual numeric fact')
        return {**result,'evidence_reference_accuracy':1.0 if result['claims'] else None,'numeric_consistency':1.0 if result['claims'] else None,
            'verification_scope':'Exact evidence IDs and values in structured claims; free-text clinical interpretation is not independently adjudicated.',
            'provider':self.last_metadata}


class LLMPolicy:
    def __init__(self,task='Analyze this ECG beat',task_id=None):self.provider=LLMProvider(task_id);self.task=task
    def select(self,obs,mask,info):
        from ..envs.action_registry import NAMES
        allowed=[NAMES[i] for i,m in enumerate(mask) if m]
        result=self.provider.complete('Choose one available ECG tool action based only on evidence and budget. Example JSON: {"action":"RUN_LR"}.',{'task':self.task,'available_actions':allowed,'state':info},ActionSchema)
        if result.get('action') not in allowed:raise ValueError('LLM selected unavailable action')
        return NAMES.index(result['action'])
