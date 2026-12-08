import inspect
import json
import pytest
from src.rl_agent.deployment.llm_provider import LLMProvider
from src.rl_agent.deployment.provider_v2 import TaskSchema, ReportSchema

@pytest.fixture
def provider(monkeypatch,tmp_path):
    module=__import__(LLMProvider.__module__,fromlist=['LLMProvider'])
    monkeypatch.setattr(module,'load_environment',lambda:None)
    monkeypatch.setattr(module,'ARTIFACTS',tmp_path)
    monkeypatch.setenv('ECG_LLM_MODEL','local-replay')
    monkeypatch.setenv('ECG_LLM_BASE_URL','http://test.invalid/v1')
    monkeypatch.setenv('ECG_LLM_MAX_REQUESTS','5')
    monkeypatch.setenv('ECG_LLM_MAX_ATTEMPTS','1')
    return LLMProvider('reproduction')

def mock_reply(monkeypatch,body):
    module=__import__(LLMProvider.__module__,fromlist=['LLMProvider'])
    class Response:
        status_code=200
        def json(self):return body
    monkeypatch.setattr(module.httpx,'post',lambda *a,**kw:Response())

def test_finish_reason_handling(provider,monkeypatch):
    mock_reply(monkeypatch,{'choices':[{'finish_reason':'length','message':{'content':'{"summary":"evidence","claims":[]}'}}],
        'usage':{'prompt_tokens':10,'completion_tokens':512}})
    with pytest.raises(ValueError,match='finish_reason'):
        provider.complete('Generate report',{},ReportSchema)

def test_stage_context_isolation(provider,monkeypatch):
    seen={}
    module=__import__(LLMProvider.__module__,fromlist=['LLMProvider'])
    class Response:
        status_code=200
        def json(self):return {'choices':[{'finish_reason':'stop','message':{'content':'{"task_summary":"continue","intent":"analyze"}'}}],'usage':{}}
    def post(*args,**kw):seen.update(kw['json']);return Response()
    monkeypatch.setattr(module.httpx,'post',post)
    provider.parse('continue',[{'role':'assistant','content':'{"status":"accepted","prediction":"N"}'}])
    assert [m['role'] for m in seen['messages']]==['system','user']

def test_failed_response_metadata(provider,monkeypatch):
    mock_reply(monkeypatch,{'choices':[{'finish_reason':'length','message':{'content':'{"summary":"unclosed'}}],
        'usage':{'completion_tokens':512}})
    with pytest.raises(ValueError):
        provider.complete('Generate report',{},ReportSchema)
    assert provider.last_metadata['finish_reason']=='length'
    assert provider.last_metadata['raw_response']=='{"summary":"unclosed'

