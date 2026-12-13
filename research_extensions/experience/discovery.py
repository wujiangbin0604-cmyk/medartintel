"""Auditable, bounded LLM tool loop. No Python/SQL supplied by the model is executed."""
from __future__ import annotations
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
from time import perf_counter, sleep
import httpx
from urllib.request import getproxies
import numpy as np
from .common import save, read, journal, jsonl, digest
from .environment import ACTIONS, matches
from .memory import Candidate, FIELDS, TYPES
from .statistics import metrics

PROMPT_VERSION='discovery-v1.0'
PROMPT='''You are an empirical experience-discovery agent for an offline ECG model-selection simulator.
Explore the historical trajectories using tools, propose observable conditions and executable actions,
test hypotheses, seek counterexamples, revise conditions, then submit at most 4 candidate experiences.
Do not assume any action or model is beneficial. Negative findings are useful. Tools report observational
associations, NOT causal effects. An independent patient-isolated replay verifier makes the final decision.
Only tool calls and concise evidence summaries are required; do not output private reasoning.
No inference-time condition may use ground truth, patient identity or unobserved model output.
Use the schema tool first. You must test and seek counterexamples before submitting a data-derived candidate.
For general-knowledge control no trajectories are available; propose explicitly untested generic candidates.
Allowed types: ''' + ', '.join(TYPES)
TOOLS=['inspect_dataset_schema','query_trajectories','compare_success_failure','analyze_action_distribution',
       'analyze_conditional_accuracy','analyze_action_outcomes','analyze_confidence_calibration','analyze_model_disagreement',
       'analyze_cost_benefit','find_counterexamples','compare_training_stages','compare_source_policies',
       'test_experience_hypothesis','submit_candidate_experience']


class DiscoveryTools:
    def __init__(self,traces,source,output):
        self.traces,self.source,self.output=traces,source,Path(output)
        self.candidates=[]; self.audit=[]

    def select(self, args):
        conditions=args.get('conditions',[])
        # Validate predicates even for querying, to exclude labels in conditions.
        if conditions:
            from .memory import Condition
            conditions=[Condition.model_validate(c).model_dump() for c in conditions]
        result=[]
        for t in self.traces:
            if any(t.get(k)!=v for k,v in args.get('filters',{}).items() if k in ['source_policy','seed','training_stage','patient_id']):
                continue
            for step in t['state_transitions']:
                if matches(step['state'],conditions):
                    result.append((t,step)); break
        return result

    def call(self,name,args):
        if name not in TOOLS:
            raise ValueError('Unknown tool')
        if name=='inspect_dataset_schema':
            result={'observable_fields':FIELDS,'actions':ACTIONS,'types':TYPES,'trajectory_count':len(self.traces),
                    'patients':sorted({t['patient_id'] for t in self.traces}),
                    'conditions_schema':{'field':'observable_fields item','op':'ge/le/eq/gt/lt','value':'number'},
                    'submit_schema':Candidate.model_json_schema(),
                    'limitations':'offline labels used only as outcomes; observations omit unpurchased probabilities; associations are not causal'}
        elif name=='submit_candidate_experience':
            candidate=Candidate.model_validate(args.get('candidate',args)).model_dump()
            if len(self.candidates)>=4:
                raise ValueError('Candidate budget exhausted')
            if self.traces and not all(any(a['tool']==n and a['ok'] for a in self.audit) for n in ['test_experience_hypothesis','find_counterexamples']):
                raise ValueError('Test a hypothesis and seek counterexamples before submitting')
            selected=self.select(candidate)
            identifier=f"{self.source}-{len(self.candidates)+1:03}"
            result={**candidate,'experience_id':identifier,'source_policy':self.source,
                    'source_seeds':sorted({t['seed'] for t,_ in selected}), 'version':1,
                    'validation_status':'pending_validation','validation_results':{},
                    'applicable_scope':{'task':['N','V'],'dataset':'MIT-BIH development patients','model_artifact_scope':'this run only'},
                    'supporting_evidence':{'sample_count':len(selected),'supporting_trajectories':[t['trajectory_id'] for t,_ in selected][:50],
                                           'source_sha256':hashlib.sha256(json.dumps(self.traces,sort_keys=True).encode()).hexdigest(),
                                           'counterexamples':[t['trajectory_id'] for t,_ in selected if not t['correct']][:20],
                                           'effect_size':None,'confidence_interval':None},
                    'expected_benefit':{'status':'hypothesis; independent validation pending'}}
            self.candidates.append(result)
            save(self.output/'candidates.json',self.candidates)
        else:
            selected=self.select(args)
            traces=[t for t,_ in selected]
            summary=metrics(traces) if traces else None
            result={'sample_count':len(traces),'patient_count':len({t['patient_id'] for t in traces}),
                    'query':args,'source':self.source,'observational':True,'summary':summary}
            if name in ['query_trajectories','find_counterexamples']:
                candidates=traces if name=='query_trajectories' else [t for t in traces if not t['correct']]
                result['trajectories']=candidates[:min(5,int(args.get('limit',3)))]
                result['counterexample_rate']=sum(not t['correct'] for t in traces)/len(traces) if traces else None
            elif name=='analyze_action_distribution':
                result['action_counts']={a:sum(a in t['actions'] for t in traces) for a in ACTIONS}
            elif name in ['analyze_action_outcomes','test_experience_hypothesis']:
                result['by_action']={a:{'n':sum(s['action']==a for _,s in selected),
                                       'final_accuracy':float(np.mean([t['correct'] for t,s in selected if s['action']==a])) if any(s['action']==a for _,s in selected) else None}
                                     for a in ACTIONS}
            elif name=='analyze_confidence_calibration':
                result['observed_models']={m:[{'range':[lo,hi], 'n':sum(m in t['model_predictions'] and lo<=max(t['model_predictions'][m])<hi for t in traces),
                                               'accuracy':float(np.mean([int(np.argmax(t['model_predictions'][m]))==t['ground_truth'] for t in traces if m in t['model_predictions'] and lo<=max(t['model_predictions'][m])<hi]))
                                               if any(m in t['model_predictions'] and lo<=max(t['model_predictions'][m])<hi for t in traces) else None}
                                              for lo,hi in [(0,.6),(.6,.8),(.8,.95),(.95,1.00001)]] for m in ACTIONS[:3]}
            elif name in ['compare_training_stages','compare_source_policies','compare_success_failure','analyze_model_disagreement']:
                grouping={'compare_training_stages':'training_stage','compare_source_policies':'source_policy','compare_success_failure':'correct'}.get(name)
                if grouping:
                    result['groups']={str(g):metrics([t for t in traces if t[grouping]==g]) for g in sorted({t[grouping] for t in traces},key=str)}
                else:
                    result['disagreement_n']=sum(len({int(np.argmax(p)) for p in t['model_predictions'].values()})>1 for t in traces)
        self.audit.append({'tool':name,'ok':True,'query':args})
        return result


def tool_schema():
    return [{'type':'function','function':{'name':n,'description':n.replace('_',' ')+'. Use conditions array and optional filters; submission uses candidate.',
            'parameters':{'type':'object','properties':{'conditions':{'type':'array','items':{'type':'object'}},
                         'filters':{'type':'object'},'limit':{'type':'integer'},'candidate':Candidate.model_json_schema()},'additionalProperties':True}}} for n in TOOLS]


def discover(traces,output,source='G8',max_rounds=12):
    output=Path(output); output.mkdir(parents=True,exist_ok=True)
    key=os.getenv('EXPERIENCE_API_KEY') or os.getenv('OPENAI_API_KEY')
    base=os.getenv('EXPERIENCE_BASE_URL',os.getenv('OPENAI_BASE_URL','https://api.openai.com/v1')).rstrip('/')
    model=os.getenv('EXPERIENCE_MODEL')
    if not key or not model or os.getenv('EXPERIENCE_EXTERNAL_DATA_AUTHORIZED')!='1':
        save(output/'status.json',{'status':'blocked','reason':'API key, explicit model or external trajectory authorization missing','mock':False})
        return []
    from src.rl_agent.deployment.provider_v3 import LLMProvider
    provider = LLMProvider()
    trace_hash=hashlib.sha256(json.dumps(traces,sort_keys=True).encode()).hexdigest()
    identity={'model':model,'base_url':base,'trace_sha256':trace_hash,'prompt_version':PROMPT_VERSION,'max_rounds':max_rounds,'source':source}
    old=read(output/'status.json',{})
    if old.get('status')=='completed' and old.get('identity')==identity:
        return read(output/'candidates.json',[])
    tools=DiscoveryTools(traces,source,output)
    tools.candidates=read(output/'candidates.json',[])
    checkpoint=read(output/'checkpoint.json',{})
    if checkpoint and checkpoint.get('identity')!=identity:
        raise ValueError('Discovery checkpoint mismatch; use a new directory')
    messages=checkpoint.get('messages',[{'role':'system','content':PROMPT},
              {'role':'user','content':f'Discover experiences from source {source}; budget {max_rounds} rounds, four candidates. General knowledge only.' if not traces else f'Explore source {source}. Start by inspecting schema.'}])
    tools.audit=checkpoint.get('audit',[])
    usage=checkpoint.get('usage',{'prompt_tokens':0,'completion_tokens':0,'api_calls':0})
    started=perf_counter(); save(output/'prompt.json',{'version':PROMPT_VERSION,'text':PROMPT})
    try:
        proxy=os.getenv('EXPERIENCE_PROXY') or getproxies().get('https') or getproxies().get('http')
        with httpx.Client(timeout=90,follow_redirects=False,trust_env=False,proxy=proxy) as client:
            for round_index in range(checkpoint.get('round',0),max_rounds):
                response=None
                payload={'model':model,'messages':messages,'tools':tool_schema(),'temperature':.2,'max_tokens':1800}
                prompt_bound=len(json.dumps(payload,ensure_ascii=False).encode('utf-8'))
                for attempt in range(provider.max_attempts):
                    # Same process-independent ledger as Agent V3. Failed transports
                    # consume their reservations. Never send on a failed reservation.
                    request_id=provider.budget.reserve(prompt_bound,1800,{
                        'stage':'EXPERIENCE_DISCOVERY','model':model,'source':source,
                        'round':round_index,'attempt':attempt+1})
                    try:
                        response=client.post(base+'/chat/completions',headers={'Authorization':'Bearer '+key},json=payload)
                        response.raise_for_status()
                        body=response.json()
                        if body['choices'][0].get('finish_reason') not in ('stop','tool_calls'):
                            raise ValueError('Incomplete experience response')
                        msg=body['choices'][0]['message']
                        raw_usage=body.get('usage') or {}
                    except Exception as exc:
                        provider.budget.finish(request_id,{},'Failed',{'error':type(exc).__name__})
                        if not isinstance(exc,(httpx.TimeoutException,httpx.HTTPStatusError,httpx.NetworkError)) or attempt+1>=provider.max_attempts:
                            raise
                        sleep(min(2**attempt,4))
                    else:
                        provider.budget.finish(request_id,raw_usage,'Completed')
                        break
                for k in ['prompt_tokens','completion_tokens']:
                    usage[k]+=int(raw_usage.get(k,0))
                usage['api_calls']+=1
                # Persist public response and calls only; provider-specific private reasoning fields are excluded.
                msg={k:v for k,v in msg.items() if k in ['role','content','tool_calls']}
                messages.append(msg)
                journal(output/'events.jsonl',{'kind':'llm_response','round':round_index,'message':msg,'usage':raw_usage,'source':source})
                for call in msg.get('tool_calls',[]) or []:
                    name=call['function']['name']
                    try:
                        args=json.loads(call['function']['arguments']); result=tools.call(name,args)
                    except (ValueError,KeyError,TypeError) as exc:
                        result={'error':str(exc)}
                    journal(output/'events.jsonl',{'kind':'tool_result','tool':name,'arguments':call['function']['arguments'],'result':result,'source':source})
                    messages.append({'role':'tool','tool_call_id':call['id'],'content':json.dumps(result,ensure_ascii=False)})
                save(output/'checkpoint.json',{'identity':identity,'messages':messages,'audit':tools.audit,'round':round_index+1,'usage':usage})
                if not msg.get('tool_calls') or len(tools.candidates)>=4:
                    break
        input_price=os.getenv('EXPERIENCE_INPUT_USD_PER_MILLION'); output_price=os.getenv('EXPERIENCE_OUTPUT_USD_PER_MILLION')
        cost=(usage['prompt_tokens']*float(input_price)+usage['completion_tokens']*float(output_price))/1e6 if input_price and output_price else None
        save(output/'status.json',{'status':'completed','identity':identity,'usage':usage,'wall_seconds':perf_counter()-started,
                                 'api_cost_usd':cost,'cost_status':'configured tariff estimate' if cost is not None else 'provider tariff unavailable; no fabricated price',
                                 'candidates':len(tools.candidates),'mock':False})
        return tools.candidates
    except Exception as exc:
        save(output/'status.json',{'status':'failed','identity':identity,'error':type(exc).__name__,
                                 'http_status':exc.response.status_code if isinstance(exc,httpx.HTTPStatusError) else None,
                                 'usage':usage,'wall_seconds':perf_counter()-started,'mock':False})
        raise RuntimeError('LLM discovery failed; resumable checkpoint saved. '+type(exc).__name__) from None


def shuffled(traces,seed=0):
    result=deepcopy(traces); rng=np.random.default_rng(seed)
    # Permute the whole outcome bundle: preserves outcome marginals, destroys state/action-to-outcome association.
    for policy in sorted({t['source_policy'] for t in result}):
        for stage in sorted({t['training_stage'] for t in result}):
            ids=[i for i,t in enumerate(result) if t['source_policy']==policy and t['training_stage']==stage]
            permutation=rng.permutation(ids)
            for i,j in zip(ids,permutation):
                for k in ['ground_truth','final_prediction','correct','abstained','total_reward']:
                    result[i][k]=deepcopy(traces[j][k])
                result[i]['source_policy']='shuffled_'+policy
                # Step rewards are offline outcomes; remove association by the same within-stage permutation.
                for s in result[i]['state_transitions']:
                    s['reward']=traces[j]['total_reward']/max(1,len(result[i]['state_transitions']))
    return result
