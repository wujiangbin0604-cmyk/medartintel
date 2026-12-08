"""V3 fair workflow check: real local ECG tools/policies + local mocked LLM, never an external medical benchmark."""
import json
import os
import time
from unittest.mock import patch
from fastapi.testclient import TestClient
from ..common import ROOT,ARTIFACTS,write
from ..deployment.task_acceptance import KINDS,summarize
from ..deployment.policy_registry import list_policies
from ..data.patient_split import indices_for
from .run_nested_cv import source_for

def main():
    folder=ARTIFACTS/'llm_v3/local_workflow'
    if (folder/'evaluation.json').exists():raise RuntimeError('Preserve prior V3 run')
    from web.backend.app import app
    source=source_for('nsvf',0);pool=indices_for(source,'outer_evaluation')
    cases=[int(pool[source.arrays['label'][pool]==k][0]) for k in range(4)]
    policies=list_policies()
    ids={alg:next(p['policy_id'] for p in policies if p.get('version')=='nested_v2' and
         p.get('protocol')=='nsvf' and p.get('outer_fold')==0 and p.get('seed')==42 and p['algorithm']==alg)
         for alg in ('dqn','qr_dqn')}
    methods=[('Rule','RULE_AGENT','rule'),('DQN','RL_AGENT',ids['dqn']),('QR-DQN','RL_AGENT',ids['qr_dqn']),
             ('LLM-local-mock','LLM_AGENT','rule'),('Hybrid-local-mock','HYBRID_AGENT',ids['dqn'])]
    class Response:
        status_code=200
        def __init__(self,data):self.data=data
        def json(self):return {'model':'local-schema-fixture','choices':[{'finish_reason':'stop','message':{'content':json.dumps(self.data)}}],
            'usage':{'prompt_tokens':10,'completion_tokens':10}}
    def post(*args,**kwargs):
        data=json.loads(kwargs['json']['messages'][-1]['content'])
        if 'available_actions' in data:
            allowed=data['available_actions']
            required=data['state'].get('analysis_scope',{}).get('unmet_tools',[])
            action=next((x for x in required if x in allowed),None)
            action=action or ('ACCEPT' if 'ACCEPT' in allowed else next((a for a in allowed if a!='ABSTAIN'),'ABSTAIN'))
            return Response({'action':action})
        if 'evidence_registry' in data:
            facts=data['evidence_registry']['facts'];priority=[];seen=set()
            for f in facts:
                if f['evidence_id'] not in seen:priority.append(f);seen.add(f['evidence_id'])
            priority += [f for f in facts if f not in priority]
            return Response({'summary':'Evidence acquired.','claims':[{k:f[k] for k in ('fact_id','evidence_id','value','unit')} for f in priority[:20]]})
        return Response({'task_summary':'analyze current request','intent':'analyze','requested_tools':[],'requested_budget':None})
    import src.rl_agent.deployment.provider_v3 as mod
    rows=[]
    with patch.object(mod,'load_environment'),patch.object(mod,'httpx') as http,patch.dict(os.environ,
        {'ECG_LLM_MODEL':'local-fixture','ECG_LLM_BASE_URL':'http://test.invalid/v1','ECG_LLM_MAX_REQUESTS':'200',
         'ECG_LLM_MAX_ATTEMPTS':'1','ECG_LLM_BUDGET_PATH':str(folder/'budget.json'),'ECG_LLM_MAX_TOTAL_TOKENS':'2000000'}):
        http.post.side_effect=post
        with TestClient(app) as client:
            for method,mode,policy_id in methods:
                sid=client.post('/api/agent/sessions',json={'title':'V3 local workflow integration'}).json()['session_id']
                previous_index=None
                for j,kind in enumerate(KINDS):
                    index=previous_index if kind=='multi_turn' else cases[j%len(cases)]
                    previous_index=index
                    started=time.perf_counter()
                    response=client.post('/api/agent/tasks',json={'session_id':sid,'heartbeat_id':str(source.ids[index]),
                        'protocol':'nsvf','outer_fold':0,'mode':mode,'policy_id':policy_id,'task_kind':kind,
                        'budget':.3 if kind=='budget' else .5,'message':kind+' current heartbeat'})
                    if response.status_code!=202:
                        rows.append({'method':method,'kind':kind,'status':'Failed','error':'HTTP '+str(response.status_code)});continue
                    tid=response.json()['task_id']
                    for _ in range(1000):
                        task=client.get('/api/agent/tasks/'+tid).json()
                        if task['status'] in ('Completed','Failed'):break
                        time.sleep(.02)
                    trajectory=client.get('/api/agent/tasks/'+tid+'/trajectory').json()['trajectory']
                    events=[json.loads(line[6:]) for line in client.get('/api/agent/tasks/'+tid+'/events').text.splitlines() if line.startswith('data: ')]
                    metadata=[task.get('llm_task_metadata',{})]+task.get('llm_action_metadata',[])+[
                        task.get('report',{}).get('llm_summary',{}).get('provider',{}),task.get('failed_provider_metadata',{})]
                    row={'method':method,'kind':kind,'status':task['status'],'completion':task.get('completion',{}),
                         'report':task.get('report',{}),'task_id':tid,'heartbeat_id':str(source.ids[index]),'ground_truth':'NSVF'[source.label(index)],
                         'latency_ms':1000*(time.perf_counter()-started),'cost':task.get('report',{}).get('cost'),
                         'error':task.get('error'),'trajectory':trajectory,'stages':task.get('stages',{}),
                         'tool_calls':sum(e['event_type']=='tool_started' for e in events),
                         'tool_successes':sum(e['event_type']=='tool_completed' for e in events),
                         'attempts':[a for meta in metadata for a in meta.get('attempts',[])]}
                    rows.append(row)
                    print(method,kind,task['status'],row['completion'].get('task_requirement_met'),flush=True)
                    write(folder/'partial.json',{'source':'local_mock_with_real_local_tools','rows':rows})
    write(folder/'evaluation.json',{'experiment_id':'agent-v3-local-workflow','source':'local_mock_with_real_local_tools',
      'actual_api_requests':0,'rows':rows,
      'summary':{method:summarize([r for r in rows if r['method']==method]) for method,_,_ in methods},
      'scope':'Same NSVF fold0 class-cycling cases, tools, costs and task requirements. Multi-turn targets the previous heartbeat. LLM uses a deterministic local fixture; scores establish integration only, not model quality. Explicit controller goals constrain native policy actions.'})
    print('SAVED '+str(folder/'evaluation.json'))

if __name__=='__main__':main()

