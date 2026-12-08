from pathlib import Path
import pytest
from src.rl_agent.experiments.compare_api_v3 import build_plan,provider_settings,budget_attempts,collect_attempts
from src.rl_agent.deployment.api_budget import APIBudgetManager

def test_matched_plan_same_heartbeat_and_budget():
    plan=build_plan('ecg')
    assert len(plan)==8
    assert plan[4]['kind']=='multi_turn' and plan[4]['case']==plan[3]['case']
    assert next(x['budget'] for x in plan if x['kind']=='budget')==.3
    assert plan==build_plan('ecg')

def test_provider_credentials_do_not_cross_endpoints(monkeypatch,tmp_path):
    import src.rl_agent.experiments.compare_api_v3 as module
    monkeypatch.setattr(module,'ROOT',tmp_path)
    (tmp_path/'.env').write_text('ECG_LLM_BASE_URL=https://api.deepseek.com/v1\nECG_LLM_API_KEY=dummy_deepseek\n')
    (tmp_path/'.env.jojocode').write_text('JOJOCODE_BASE_URL=https://jojocode.com\nJOJOCODE_API_KEY=dummy_jojo\n')
    assert provider_settings('deepseek')['ECG_LLM_API_KEY']=='dummy_deepseek'
    assert provider_settings('jojocode-sol61')['ECG_LLM_API_KEY']=='dummy_jojo'
    assert provider_settings('jojocode-sol62')['ECG_LLM_MODEL']=='gpt-6.2-sol'

def test_failed_action_calls_count_from_shared_ledger(tmp_path):
    manager=APIBudgetManager(tmp_path/'budget.json',max_requests=3,max_tokens=1000)
    rid=manager.reserve(10,10,{'task_id':'task_A','stage':'ACTION_SELECTION'})
    manager.finish(rid,{'prompt_tokens':10,'completion_tokens':2},'Failed',
                   {'request_id':rid,'task_id':'task_A','status':'Failed','attempt':1})
    assert collect_attempts({})==[]
    attempts=budget_attempts(manager,'task_A')
    assert len(attempts)==1 and attempts[0]['status']=='Failed'
    assert budget_attempts(manager,'task_B')==[]

def test_collector_does_not_double_count_failed_operation():
    attempt={'request_id':'same','status':'Failed'}
    task={'llm_task_metadata':{'attempts':[attempt]},'failed_provider_metadata':{'attempts':[attempt]}}
    assert collect_attempts(task)==[attempt]


def test_action_schema_excludes_executed_tools(monkeypatch,tmp_path):
    import json
    import numpy as np
    import src.rl_agent.deployment.provider_v3 as module
    from src.rl_agent.deployment.provider_v3 import LLMPolicy,LLMProvider
    from src.rl_agent.deployment.api_budget import APIBudgetManager
    monkeypatch.setattr(module,'load_environment',lambda:None)
    monkeypatch.setattr(module,'ARTIFACTS',tmp_path)
    monkeypatch.setenv('ECG_LLM_MODEL','test-model')
    monkeypatch.setenv('ECG_LLM_BASE_URL','http://test.invalid/v1')
    seen=[]
    class Response:
        status_code=200
        def json(self):return {'choices':[{'finish_reason':'stop','message':{'content':'{"action":"ABSTAIN"}'}}],
                              'usage':{'prompt_tokens':1,'completion_tokens':1}}
    def post(*args,**kwargs):seen.append(kwargs['json']);return Response()
    monkeypatch.setattr(module.httpx,'post',post)
    provider=LLMProvider('repeat-rr',budget=APIBudgetManager(tmp_path/'budget.json',max_requests=1))
    policy=LLMPolicy('Obtain ANALYZE_RR evidence',provider=provider)
    mask=np.array([True,True,True,False,True,True,True,False,True])
    result=policy.select(np.zeros(82),mask,{'evidence':{'ANALYZE_RR':[.8]},'analysis_scope':{'satisfied':True,'unmet_tools':[]}})
    assert result==8
    system=seen[0]['messages'][0]['content']
    schema=json.loads(system.split('JSON Schema: ',1)[1].split('\nCurrent stage constraints:',1)[0])
    allowed=schema['properties']['action']
    assert 'ANALYZE_RR' not in allowed.get('enum',[allowed.get('const')])
    payload=json.loads(seen[0]['messages'][-1]['content'])
    assert payload['already_executed_tools']==['ANALYZE_RR']


def test_repeat_tool_response_recovers_with_narrowed_schema(monkeypatch,tmp_path):
    import json
    import numpy as np
    import src.rl_agent.deployment.provider_v3 as module
    from src.rl_agent.deployment.provider_v3 import LLMPolicy,LLMProvider
    from src.rl_agent.deployment.api_budget import APIBudgetManager
    monkeypatch.setattr(module,'load_environment',lambda:None)
    monkeypatch.setattr(module,'ARTIFACTS',tmp_path)
    monkeypatch.setenv('ECG_LLM_MODEL','test-model')
    monkeypatch.setenv('ECG_LLM_BASE_URL','http://test.invalid/v1')
    values=['ANALYZE_RR','ABSTAIN']
    class Response:
        status_code=200
        def __init__(self,action):self.action=action
        def json(self):return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'action':self.action})}}],
                              'usage':{'prompt_tokens':10,'completion_tokens':5}}
    monkeypatch.setattr(module.httpx,'post',lambda *a,**k:Response(values.pop(0)))
    provider=LLMProvider('rr-recovery',budget=APIBudgetManager(tmp_path/'budget.json',max_requests=2,max_tokens=30000))
    policy=LLMPolicy('Obtain RR evidence',provider=provider)
    assert policy.select(np.zeros(82),np.array([1,1,1,0,1,1,1,0,1],dtype=bool),
             {'evidence':{'ANALYZE_RR':[.8]},'analysis_scope':{'unmet_tools':[]}})==8
    assert provider.last_metadata['retry_success']
    assert 'literal_error' in provider.last_metadata['attempts'][0]['error']
    assert provider.last_metadata['attempts'][0]['raw_response']=='{"action": "ANALYZE_RR"}'

