"""Small real-service task suite; language completion and classification are separate."""
import time
import json
import numpy as np
from fastapi.testclient import TestClient
from ..common import ARTIFACTS,read,write
from ..data.patient_split import indices_for
from .run_nested_cv import source_for

TASKS=[('single_beat','分析当前心拍。'),('compare','比较当前心拍的模型证据。'),('rr','解释可获得的历史RR节律证据。'),
       ('conflict','如模型证据存在冲突，请据实说明。'),('multi_turn','结合上一轮结果继续解释这个心拍。'),
       ('report','生成有证据引用的完整研究分析报告。'),('budget','在给定预算内完成分析，不能超额调用。'),('trace','列出每个数值结论对应的证据来源。')]


def requirement_met(kind,task,previous):
    if task.get('status')!='Completed':return False
    report=task.get('report',{});evidence=report.get('evidence',{});summary=report.get('llm_summary',{})
    predictors=set(evidence)&{'RUN_CNN','RUN_RF','RUN_LR','RUN_FUSION'}
    if kind=='single_beat':return bool(predictors)
    if kind in ('compare','conflict'):return len(predictors)>=2
    if kind=='rr':return 'ANALYZE_RR' in evidence
    if kind=='multi_turn':return bool(previous) and task.get('mode') in ('HYBRID_AGENT','LLM_AGENT') and bool(summary)
    if kind=='report':return bool(summary.get('claims'))
    if kind=='budget':return report.get('cost',float('inf'))<=.3+1e-8
    if kind=='trace':return bool(summary.get('claims')) and summary.get('evidence_reference_accuracy')==1.
    return False


def main():
    source=source_for('nsvf',0);pool=indices_for(source,'outer_evaluation')
    # Predeclared class-cycling cases, not selection by observed policy success.
    cases=[]
    for k in range(4):
        ids=pool[source.arrays['label'][pool]==k]
        if len(ids):cases.append(int(ids[0]))
    from web.backend.app import app
    from ..deployment.policy_registry import list_policies
    policies=list_policies()
    ids={a:next((p['policy_id'] for p in policies if p.get('version')=='nested_v2' and p.get('protocol')=='nsvf' and p.get('outer_fold')==0 and p['algorithm']==a and p.get('seed')==42),None) for a in ('dqn','qr_dqn')}
    if not all(ids.values()):raise RuntimeError('Freeze fold0 seed42 DQN and QR-DQN before the task comparison')
    methods=[('Rule','RULE_AGENT','rule'),('LLM','LLM_AGENT','rule'),('DQN','RL_AGENT',ids['dqn']),
             ('QR-DQN','RL_AGENT',ids['qr_dqn']),('Hybrid','HYBRID_AGENT',ids['dqn'])]
    rows=[]
    with TestClient(app) as client:
        for method,mode,policy_id in methods:
            sid=client.post('/api/agent/sessions',json={'title':'Round two fixed task evaluation'}).json()['session_id']
            previous=[]
            for j,(kind,message) in enumerate(TASKS):
                index=cases[j%len(cases)];started=time.perf_counter()
                required=['RUN_CNN','RUN_RF'] if kind in ('compare','conflict') else ['ANALYZE_RR'] if kind=='rr' else []
                response=client.post('/api/agent/tasks',json={'session_id':sid,'heartbeat_id':str(source.ids[index]),'policy_id':policy_id,
                    'mode':mode,'protocol':'nsvf','outer_fold':0,'budget':.3 if kind=='budget' else .5,'message':message,'required_tools':required})
                if response.status_code!=202:
                    rows.append({'method':method,'task':kind,'status':'Failed','http_status':response.status_code});continue
                task_id=response.json()['task_id']
                for _ in range(600):
                    task=client.get('/api/agent/tasks/'+task_id).json()
                    if task['status'] in ('Completed','Failed','Cancelled'):break
                    time.sleep(.2)
                trajectory=client.get('/api/agent/tasks/'+task_id+'/trajectory').json()['trajectory']
                events=[json.loads(line[6:]) for line in client.get('/api/agent/tasks/'+task_id+'/events').text.splitlines() if line.startswith('data: ')]
                report=task.get('report',{});llm=report.get('llm_summary',{})
                rows.append({'method':method,'task':kind,'status':task['status'],'task_id':task_id,'heartbeat_id':str(source.ids[index]),
                   'task_requirement_met':requirement_met(kind,task,previous),
                   'latency_ms':1000*(time.perf_counter()-started),'tool_calls':sum(s['event_type']=='tool_started' for s in events),
                   'tool_successes':sum(s['event_type']=='tool_completed' for s in events),'cost':report.get('cost'),
                   'prediction':report.get('prediction'),'ground_truth':'NSVF'[source.label(index)],'accepted':report.get('status')=='accepted',
                   'evidence_reference_accuracy':llm.get('evidence_reference_accuracy'),'numeric_consistency':llm.get('numeric_consistency'),
                   'usage':llm.get('provider',{}).get('usage'),'error':task.get('error'),'required_tools':required,
                   'report':report,'trajectory':trajectory,'events':events})
                previous.append(task_id)
                write(ARTIFACTS/'llm/evaluation.json',{'status':'Running','rows':rows,'scope':'8 predefined tasks per method, class-cycling cases; task study, not cohort classification confirmation'})
                print(method,kind,task['status'],flush=True)
    usage=read(ARTIFACTS/'llm/usage.json');summary=[]
    for row in rows:
        calls=[c for c in usage['calls'] if c.get('task_id')==row.get('task_id') and row.get('task_id')]
        row['api_calls']=len(calls)
        row['prompt_tokens']=sum(c['usage'].get('prompt_tokens',0) for c in calls)
        row['completion_tokens']=sum(c['usage'].get('completion_tokens',0) for c in calls)
        row['peak_price_estimate_usd']=sum(c.get('peak_price_estimate_usd',0) for c in calls)
    for method,_,_ in methods:
        r=[v for v in rows if v['method']==method]
        decisions=[v for v in r if v.get('report',{}).get('status') in ('accepted','abstained')];accepted=[v for v in decisions if v.get('accepted')]
        wrong=sum(v.get('prediction')!=v.get('ground_truth') for v in accepted)
        calls=sum(v.get('tool_calls',0) for v in r)
        summary.append({'method':method,'tasks':len(r),'completion_rate':sum(v['status']=='Completed' for v in r)/len(r),
                        'task_requirement_success_rate':sum(v.get('task_requirement_met',False) for v in r)/len(r),
                        'classification_decisions':len(decisions),'classification_coverage':len(accepted)/len(decisions) if decisions else None,
                        'classification_selective_risk':wrong/len(accepted) if accepted else None,
                        'tool_success_rate':sum(v.get('tool_successes',0) for v in r)/calls if calls else None,
                        'average_tool_calls':float(np.mean([v.get('tool_calls',0) for v in r])),
                        'average_latency_ms':float(np.mean([v.get('latency_ms',0) for v in r])),
                        'prompt_tokens':sum(v['prompt_tokens'] for v in r),'completion_tokens':sum(v['completion_tokens'] for v in r),
                        'peak_price_estimate_usd':sum(v['peak_price_estimate_usd'] for v in r)})
    failures=[{'method':row.get('method'),'task':row.get('task'),'status':row.get('status'),'error':row.get('error')}
              for row in rows if row.get('status')!='Completed']
    usage=read(ARTIFACTS/'llm/usage.json')
    status='Completed' if not failures else 'CompletedWithTaskFailures'
    write(ARTIFACTS/'llm/evaluation.json',{'status':status,'failures':failures,'rows':rows,'summary':summary,'provider_usage':usage,
          'request_budget':{'used':usage['requests'],'maximum':int(__import__('os').getenv('ECG_LLM_MAX_REQUESTS','40'))},
          'scope':'All methods share explicit structured evidence goals for comparison/RR tasks. Workflow completion, task requirements, structured claims and classification are separate. Eight repeated class-cycling tasks per method are descriptive, not an independent cohort or clinical language-quality validation.'})


if __name__=='__main__':main()
