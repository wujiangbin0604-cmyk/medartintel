"""Authorized six-call synthetic compatibility benchmark; never opens ECG patient data."""
import json
import os
import time
from pathlib import Path
from . import __name__ as _unused
from ..common import ARTIFACTS, write
from ..deployment.api_budget import APIBudgetManager
from ..deployment.provider_v3 import LLMProvider
from ..deployment.contracts import ActionSchema, Stage
from ..deployment.evidence_facts import FactRegistry

def main():
    cfg=dict(line.split('=',1) for line in (Path.cwd()/'.env.jojocode').read_text(encoding='utf-8').splitlines() if '=' in line)
    os.environ['ECG_LLM_BASE_URL']=cfg['JOJOCODE_BASE_URL']
    os.environ['ECG_LLM_API_KEY']=cfg['JOJOCODE_API_KEY']
    os.environ['ECG_LLM_MAX_ATTEMPTS']='1'
    out=ARTIFACTS/'llm_v3/jojocode'
    if (out/'evaluation.json').exists():raise RuntimeError('Preserve existing benchmark; use a new experiment version before rerunning')
    budget=APIBudgetManager(out/'budget.json',max_requests=6,max_tokens=100000,deadline=time.time()+600)
    rows=[]
    for model in ['gpt-6.1-sol','gpt-6.2-sol']:
        os.environ['ECG_LLM_MODEL']=model
        for kind in ['task_parsing','action_selection','report_generation']:
            provider=LLMProvider('synthetic-'+model+'-'+kind,budget=budget,max_attempts=1)
            started=time.perf_counter();result=None;error=None
            try:
                if kind=='task_parsing':
                    result=provider.parse('Analyze synthetic heartbeat DEMO_01. Obtain ANALYZE_RR evidence. Tool budget is 0.30.')
                    assert result['requested_tools']==['ANALYZE_RR'] and result['requested_budget']==.3
                elif kind=='action_selection':
                    def validate(x):
                        if x['action'] not in ['ANALYZE_RR','ABSTAIN']:raise ValueError('Unavailable action')
                        return x
                    result=provider.complete('',{'task':'Obtain requested RR evidence before stopping.',
                        'available_actions':['ANALYZE_RR','ABSTAIN'],'state':{'remaining_budget':.3,'evidence':{}}},
                        ActionSchema,stage=Stage.ACTION_SELECTION,semantic=validate)
                    if result['action']!='ANALYZE_RR':raise ValueError('Requested feasible RR evidence was not selected')
                else:
                    registry=FactRegistry.from_evidence(provider.task_id,{'RUN_LR':[.72,.08,.18,.02],
                        'ANALYZE_RR':[.8,.82,.9756,1.0,.8,.02,.0244]},scope={'budget':.3,'cost':.05})
                    result=provider.report({},task='Summarize synthetic LR probabilities and RR evidence, citing at least one probability and one RR fact.',
                        registry=registry)
                    used={c['evidence_id'] for c in result['claims']}
                    if not {'RUN_LR','ANALYZE_RR'}<=used:raise ValueError('Requested probability and RR evidence both need citations')
            except Exception as exc:error=f'{type(exc).__name__}: {exc}'
            metadata=provider.last_metadata
            row={'model_alias':model,'task':kind,'status':'Completed' if error is None else 'Failed',
                 'error':error,'result':result,'provider':metadata,'latency_ms':1000*(time.perf_counter()-started)}
            rows.append(row)
            write(out/'partial.json',{'experiment_id':'jojocode-synthetic-contract-v3','data_scope':'synthetic only','rows':rows})
            print(json.dumps({'model':model,'task':kind,'status':row['status'],'error':error,
                'finish_reason':metadata.get('finish_reason'),'tokens':metadata.get('usage'),'latency_ms':round(row['latency_ms'])},ensure_ascii=False),flush=True)
    summary=[]
    for model in ['gpt-6.1-sol','gpt-6.2-sol']:
        group=[r for r in rows if r['model_alias']==model]
        summary.append({'model_alias':model,'successful':sum(r['status']=='Completed' for r in group),'tasks':len(group),
            'mean_latency_ms':sum(r['latency_ms'] for r in group)/len(group),
            'prompt_tokens':sum(r['provider'].get('usage',{}).get('prompt_tokens',0) for r in group),
            'completion_tokens':sum(r['provider'].get('usage',{}).get('completion_tokens',0) for r in group)})
    write(out/'evaluation.json',{'experiment_id':'jojocode-synthetic-contract-v3',
       'status':'Completed' if all(r['status']=='Completed' for r in rows) else 'CompletedWithTaskFailures',
       'data_scope':'Synthetic tool values; no project ECG or patient context transmitted.',
       'rows':rows,'summary':summary,'request_budget':budget.snapshot(),
       'limitations':['Six calls only; not a clinical or cohort evaluation.',
          'Model names and served_model are endpoint-reported aliases; upstream model identity not independently verified.',
          'No verified billing rates supplied; monetary cost unavailable.']})
    print('SAVED '+str(out/'evaluation.json'),flush=True)

if __name__=='__main__':main()

