"""Actual API + real local ECG tools + a synthetic deterministic LLM transport."""
import json
import time
from fastapi.testclient import TestClient
from web.backend.app import app
import src.rl_agent.deployment.provider_v3 as provider_module

def install_transport(monkeypatch,tmp_path,report_failure=False):
    monkeypatch.setattr(provider_module,'load_environment',lambda:None)
    monkeypatch.setattr(provider_module,'ARTIFACTS',tmp_path)
    monkeypatch.setenv('ECG_LLM_MODEL','mock')
    monkeypatch.setenv('ECG_LLM_BASE_URL','http://test.invalid/v1')
    monkeypatch.setenv('ECG_LLM_MAX_REQUESTS','30')
    monkeypatch.setenv('ECG_LLM_MAX_ATTEMPTS','1')
    requests=[]
    class Response:
        status_code=200
        def __init__(self,obj):self.obj=obj
        def json(self):return {'model':'local-mock','choices':[{'finish_reason':'stop','message':{'content':json.dumps(self.obj)}}],
                              'usage':{'prompt_tokens':10,'completion_tokens':10}}
    def post(*args,**kw):
        req=kw['json'];requests.append(req)
        data=json.loads(req['messages'][-1]['content'])
        if 'evidence_registry' in data:
            if report_failure:return Response({'summary':'empty','claims':[]})
            facts=data['evidence_registry']['facts']
            values=[{k:x[k] for k in ('fact_id','evidence_id','value','unit')} for x in facts[:10]]
            return Response({'summary':'Evidence acquired.','claims':values})
        return Response({'task_summary':'analyze','intent':'analyze','requested_tools':[],'requested_budget':None})
    monkeypatch.setattr(provider_module.httpx,'post',post)
    return requests

def wait(client,tid):
    for _ in range(300):
        task=client.get('/api/agent/tasks/'+tid).json()
        if task['status'] in ('Completed','Failed'):return task
        time.sleep(.03)
    raise AssertionError('API task timeout')

def run(client,beat,sid,kind='single_beat'):
    r=client.post('/api/agent/tasks',json={'session_id':sid,'heartbeat_id':beat,'mode':'HYBRID_AGENT',
        'policy_id':'fixed_fusion','task_kind':kind,'message':'analyze this same heartbeat'})
    assert r.status_code==202
    return wait(client,r.json()['task_id'])

def test_hybrid_end_to_end(monkeypatch,tmp_path):
    requests=install_transport(monkeypatch,tmp_path)
    with TestClient(app) as client:
        beat=client.get('/api/agent/samples').json()['samples'][0]['heartbeat_id']
        sid=client.post('/api/agent/sessions',json={}).json()['session_id']
        task=run(client,beat,sid)
        assert task['status']=='Completed',task.get('error')
        assert all(task['completion'].values())
        assert task['evidence_registry']['task_id']==task['task_id']
        assert task['report']['llm_summary']['numeric_consistency']==1.
        second=run(client,beat,sid,'multi_turn')
        assert second['status']=='Completed' and second['completion']['task_requirement_met']
        assert any('previous_valid_states' in json.loads(x['messages'][-1]['content']) for x in requests)
        assert client.get('/api/agent/contracts').json()['schemas']['ReportSchema']['required']==['summary','claims']

def test_report_failure_preserves_decision(monkeypatch,tmp_path):
    install_transport(monkeypatch,tmp_path,report_failure=True)
    with TestClient(app) as client:
        beat=client.get('/api/agent/samples').json()['samples'][0]['heartbeat_id']
        sid=client.post('/api/agent/sessions',json={}).json()['session_id']
        task=run(client,beat,sid)
        assert task['status']=='Failed'
        assert task['completion']['classification_completed'] is True
        assert task['completion']['report_completed'] is False
        assert task['report']['status'] in ('accepted','abstained')
        assert task['evidence_registry']['facts']
        assert task['stages']['REPORT_GENERATION']['status']=='Failed'
        assert client.get('/api/agent/tasks/'+task['task_id']+'/trajectory').json()['trajectory']


def test_failed_next_action_preserves_completed_tool_goal(monkeypatch,tmp_path):
    install_transport(monkeypatch,tmp_path)
    original_post=provider_module.httpx.post
    class ActionResponse:
        status_code=200
        def json(self):return {'choices':[{'finish_reason':'stop','message':{'content':'{"action":"ANALYZE_RR"}'}}],
                              'usage':{'prompt_tokens':10,'completion_tokens':10}}
    def post(*args,**kw):
        data=json.loads(kw['json']['messages'][-1]['content'])
        return ActionResponse() if 'available_actions' in data else original_post(*args,**kw)
    monkeypatch.setattr(provider_module.httpx,'post',post)
    with TestClient(app) as client:
        beat=client.get('/api/agent/samples').json()['samples'][0]['heartbeat_id']
        response=client.post('/api/agent/tasks',json={'heartbeat_id':beat,'mode':'LLM_AGENT',
            'task_kind':'rr','message':'Obtain RR evidence'})
        task=wait(client,response.json()['task_id'])
        assert task['status']=='Failed'
        assert task['completion']['classification_completed'] is False
        assert task['evidence_registry']['facts']
        assert task['completion']['tools_completed'] is True

