"""Fresh matched API comparison; explicit scope/model selection and a shared run budget."""
import argparse
import hashlib
import json
import logging
import os
import time
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from ..common import ROOT, ARTIFACTS, read, write
from ..deployment.api_budget import APIBudgetManager, BudgetExceeded
from ..deployment.provider_v3 import LLMProvider
from ..deployment.contracts import Stage, ActionSchema
from ..deployment.evidence_facts import FactRegistry
from ..deployment.task_acceptance import KINDS, summarize

TARGETS={
 'deepseek':('deepseek-v4-pro','deepseek'),
 'jojocode-sol61':('gpt-6.1-sol','jojocode'),
 'jojocode-sol62':('gpt-6.2-sol','jojocode'),
}
MESSAGES={
 'single_beat':'Analyze this heartbeat, classify or abstain, and generate an evidence-backed report.',
 'compare':'Run and compare RUN_CNN and RUN_RF for this heartbeat. Cite facts from both models.',
 'rr':'Obtain ANALYZE_RR and cite its acquired RR interval evidence.',
 'conflict':'Run RUN_CNN and RUN_RF; explain agreement or conflict using facts from both.',
 'multi_turn':'Continue analysis of the SAME heartbeat from the prior turn; inherit its valid evidence and explain the current result.',
 'report':'Generate a complete research report with acquired numerical evidence references.',
 'budget':'Complete analysis within the tool budget of 0.30; classify or abstain without exceeding it.',
 'trace':'Generate a replayable tool trace and cite the source of numerical statements.',
}
def read_config(path):
    return dict(line.split('=',1) for line in Path(path).read_text(encoding='utf-8-sig').splitlines()
                if '=' in line and not line.lstrip().startswith('#'))

def provider_settings(target):
    model,endpoint=TARGETS[target]
    cfg=read_config(ROOT/('.env' if endpoint=='deepseek' else '.env.jojocode'))
    return {'ECG_LLM_BASE_URL':cfg.get('ECG_LLM_BASE_URL') if endpoint=='deepseek' else cfg['JOJOCODE_BASE_URL'],
            'ECG_LLM_API_KEY':cfg.get('ECG_LLM_API_KEY') if endpoint=='deepseek' else cfg['JOJOCODE_API_KEY'],
            'ECG_LLM_MODEL':model}

def build_plan(scope):
    # Multi-turn always shares the previous heartbeat, across every target and mode.
    cases=[0,1,2,3,3,1,2,3]
    return [{'kind':kind,'case':cases[i],'budget':.3 if kind=='budget' else .5,'message':MESSAGES[kind]}
            for i,kind in enumerate(KINDS)]

def collect_attempts(task):
    values=[task.get('llm_task_metadata',{})]+task.get('llm_action_metadata',[])+[
        task.get('report',{}).get('llm_summary',{}).get('provider',{}),task.get('failed_provider_metadata',{})]
    # Failed operations can occur in more than one task field; one request has one denominator entry.
    found={}
    for meta in values:
        for attempt in meta.get('attempts',[]):
            found[attempt['request_id']]=attempt
    return list(found.values())

def budget_attempts(manager,task_id):
    # The shared ledger is authoritative, including action failures that never returned to the API.
    return [call['metadata'] for call in manager.snapshot()['calls']
            if call.get('metadata',{}).get('task_id')==task_id and call['status']!='Reserved']

def synthetic_case(number):
    return {'RUN_CNN':[[.75,.08,.15,.02],[.10,.65,.20,.05],[.05,.08,.82,.05],[.15,.10,.25,.50]][number],
      'RUN_RF':[[.80,.07,.10,.03],[.15,.60,.20,.05],[.08,.12,.70,.10],[.25,.15,.35,.25]][number],
      'ANALYZE_RR':[.8,.82,.9756,1.0,.8,.02,.0244]}

def synthetic_run(target,folder,manager):
    rows=[];context=[]
    for case in build_plan('synthetic'):
        tid='synthetic-'+uuid4().hex
        provider=LLMProvider(tid,budget=manager,max_attempts=3)
        attempts=[];started=time.perf_counter();result=None;error=None
        completion={k:False for k in ('workflow_completed','task_requirement_met','tools_completed',
          'classification_completed','report_completed','schema_valid','evidence_valid','numeric_consistent')}
        try:
            parsed=provider.parse(case['message'],context if case['kind']=='multi_turn' else None)
            attempts+=provider.last_metadata.get('attempts',[])
            evidence=synthetic_case(case['case'])
            registry=FactRegistry.from_evidence(tid,evidence,scope={'budget':case['budget'],'cost':.15,'tool_calls':3})
            summary=provider.report(evidence,context if case['kind']=='multi_turn' else None,
                task=case['message'],scope={'budget':case['budget'],'cost':.15},registry=registry)
            attempts+=provider.last_metadata.get('attempts',[])
            cited={c['evidence_id'] for c in summary['claims']}
            task_met=bool(summary['claims'])
            if case['kind'] in ('compare','conflict'):task_met={'RUN_CNN','RUN_RF'}<=cited
            if case['kind']=='rr':task_met='ANALYZE_RR' in cited
            completion.update(workflow_completed=True,task_requirement_met=False,tools_completed=False,
                 report_completed=True,schema_valid=True,evidence_valid=True,numeric_consistent=True)
            result={'parsed_task':parsed,'llm_summary':summary,'evidence':evidence,'cost':.15,'budget':case['budget']}
            status='Completed'
            context=[{'state':{'task_id':tid,'heartbeat_id':'SYNTHETIC_'+str(case['case']),'evidence':evidence,'cost':.15}}]
        except Exception as exc:
            error=f'{type(exc).__name__}: {exc}';status='Failed'
            attempts+=provider.last_metadata.get('attempts',[])
        row={'target':target,'method':'structured_synthetic','kind':case['kind'],'case':case['case'],
             'task_id':tid,'status':status,'error':error,'completion':completion,'report':result or {},
             'attempts':budget_attempts(manager,tid),
             'latency_ms':1000*(time.perf_counter()-started),'tool_calls':0,'tool_successes':0,
             'structured_contract_met':completion['report_completed'] and task_met if status=='Completed' else False,
             'scope':'Synthetic fact fixture, no ECG classification or actual tool execution; classification metrics are not applicable.'}
        rows.append(row);write(folder/'partial.json',{'status':'Running','rows':rows})
        print(json.dumps({'target':target,'kind':case['kind'],'status':status,'structured_contract_met':row['structured_contract_met'],
          'error':error,'requests':manager.snapshot()['requests']},ensure_ascii=False),flush=True)
    return rows

def ecg_run(target,folder,manager,kinds=None,modes=None):
    import numpy as np
    from fastapi.testclient import TestClient
    from .run_nested_cv import source_for
    from ..data.patient_split import indices_for
    from ..deployment.policy_registry import list_policies
    from web.backend.app import app
    source=source_for('nsvf',0);pool=indices_for(source,'outer_evaluation')
    cases=[int(pool[source.arrays['label'][pool]==k][0]) for k in range(4)]
    policy_id=next(p['policy_id'] for p in list_policies() if p.get('version')=='nested_v2' and
        p.get('protocol')=='nsvf' and p.get('outer_fold')==0 and p.get('seed')==42 and p['algorithm']=='dqn')
    rows=[]
    # Both API stages and native LLM action calls use the SAME manager, not separate allowances.
    import src.rl_agent.deployment.provider_v3 as module
    original=module.LLMProvider.__init__
    def init(instance,task_id=None,budget=None,max_attempts=None):
        original(instance,task_id,budget=manager,max_attempts=max_attempts or 3)
    with patch.object(module.LLMProvider,'__init__',init),TestClient(app) as client:
        for method,mode,pid in [('LLM','LLM_AGENT','rule'),('Hybrid','HYBRID_AGENT',policy_id)]:
            if modes and method not in modes:continue
            sid=client.post('/api/agent/sessions',json={'title':'Matched API V3 rerun: '+target}).json()['session_id']
            for case in build_plan('ecg'):
                if kinds and case['kind'] not in kinds:continue
                index=cases[case['case']];started=time.perf_counter()
                response=client.post('/api/agent/tasks',json={'session_id':sid,'heartbeat_id':str(source.ids[index]),
                    'protocol':'nsvf','outer_fold':0,'mode':mode,'policy_id':pid,'task_kind':case['kind'],
                    'budget':case['budget'],'message':case['message']})
                if response.status_code!=202:
                    rows.append({'target':target,'method':method,'kind':case['kind'],'status':'Failed',
                        'completion':{},'error':'HTTP '+str(response.status_code)});continue
                tid=response.json()['task_id'];deadline=time.monotonic()+600
                while True:
                    task=client.get('/api/agent/tasks/'+tid).json()
                    if task['status'] in ('Completed','Failed','Cancelled'):break
                    if time.monotonic()>deadline:
                        client.post('/api/agent/tasks/'+tid+'/cancel')
                        # An in-flight provider call must finish before target configuration can change.
                        deadline=time.monotonic()+180
                    time.sleep(.2)
                trajectory=client.get('/api/agent/tasks/'+tid+'/trajectory').json()['trajectory']
                events=[json.loads(line[6:]) for line in client.get('/api/agent/tasks/'+tid+'/events').text.splitlines() if line.startswith('data: ')]
                row={'target':target,'method':method,'kind':case['kind'],'case':case['case'],'status':task['status'],
                   'task_id':tid,'heartbeat_id':str(source.ids[index]),'completion':task.get('completion',{}),
                   'report':task.get('report',{}),'error':task.get('error'),'trajectory':trajectory,
                   'ground_truth':'NSVF'[source.label(index)],'attempts':budget_attempts(manager,tid),'stages':task.get('stages',{}),
                   'latency_ms':1000*(time.perf_counter()-started),'cost':task.get('report',{}).get('cost'),
                   'tool_calls':sum(e['event_type']=='tool_started' for e in events),
                   'tool_successes':sum(e['event_type']=='tool_completed' for e in events)}
                rows.append(row);write(folder/'partial.json',{'status':'Running','rows':rows})
                print(json.dumps({'target':target,'method':method,'kind':case['kind'],'status':task['status'],
                   'task_met':row['completion'].get('task_requirement_met'),'error':row['error'],
                   'requests':manager.snapshot()['requests']},ensure_ascii=False),flush=True)
    return rows

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--run-id',required=True)
    p.add_argument('--target',choices=list(TARGETS),required=True)
    p.add_argument('--scope',choices=['synthetic','ecg'],required=True)
    p.add_argument('--max-requests',type=int,default=240)
    p.add_argument('--max-tokens',type=int,default=3000000)
    p.add_argument('--kinds',nargs='+',choices=list(KINDS))
    p.add_argument('--modes',nargs='+',choices=['LLM','Hybrid'])
    p.add_argument('--shared-budget-run')
    args=p.parse_args()
    if args.kinds and 'multi_turn' in args.kinds and 'conflict' not in args.kinds:
        raise ValueError('multi_turn requires its same-heartbeat conflict setup in a targeted run')
    if Path(args.run_id).name!=args.run_id:raise ValueError('run-id must be a simple directory name')
    run=ARTIFACTS/'llm_v3/api_comparisons'/args.run_id;folder=run/args.target
    if folder.exists():raise FileExistsError('Preserve completed or partial experiments; use a fresh run ID')
    folder.mkdir(parents=True)
    budget_root=ARTIFACTS/'llm_v3/api_comparisons'/(args.shared_budget_run or args.run_id)
    if args.shared_budget_run and Path(args.shared_budget_run).name!=args.shared_budget_run:raise ValueError('Invalid shared budget run')
    manager=APIBudgetManager(budget_root/'budget.json',max_requests=args.max_requests,max_tokens=args.max_tokens,deadline=time.time()+3600)
    cfg=provider_settings(args.target)
    manifest={'target':args.target,'provider':cfg['ECG_LLM_BASE_URL'],'model_alias':cfg['ECG_LLM_MODEL'],
      'scope':args.scope,'plan':[c for c in build_plan(args.scope) if not args.kinds or c['kind'] in args.kinds],
      'modes':args.modes or ['LLM','Hybrid'],'shared_budget_run':args.shared_budget_run,
      'requested_scope':args.scope,'max_attempts':3,
      'implementation_sha256':{str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest()
        for path in [Path(__file__),ROOT/'src/rl_agent/deployment/provider_v3.py',ROOT/'src/rl_agent/deployment/contracts.py',
                     ROOT/'src/rl_agent/deployment/task_acceptance.py']},
      'context':'Fresh rerun explicitly requested by user on 2026-12-08; old request ledgers and results remain unchanged.',
      'monetary_cost':'Unknown until a verified tariff or invoice is available.'}
    write(folder/'manifest.json',manifest)
    logging.getLogger('httpx').setLevel(logging.WARNING)
    logging.getLogger('ecg_ai.api').setLevel(logging.WARNING)
    with patch.dict(os.environ,cfg):
        rows=synthetic_run(args.target,folder,manager) if args.scope=='synthetic' else ecg_run(args.target,folder,manager,args.kinds,args.modes)
    methods=sorted({r['method'] for r in rows})
    write(folder/'evaluation.json',{'run_id':args.run_id,'target':args.target,'scope':args.scope,'source':'real_api',
      'status':'Completed' if all(r['status']=='Completed' for r in rows) else 'CompletedWithTaskFailures',
      'rows':rows,'summary':{m:summarize([r for r in rows if r['method']==m]) for m in methods},
      'request_budget':manager.snapshot(),
      'limitations':['Small fixed-task suite, not a patient-level clinical benchmark.',
                     'Endpoint-reported model aliases are not independently verified.',
                     'Money cost unknown; task tool cost and API billing cost are different quantities.']})
    print('SAVED '+str(folder/'evaluation.json'),flush=True)

if __name__=='__main__':main()

