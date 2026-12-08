import json
import time
from concurrent.futures import ThreadPoolExecutor
import pytest
from pydantic import ValidationError
from src.rl_agent.deployment.contracts import TaskSchema, ReportSchema, Stage, SCHEMAS
from src.rl_agent.deployment.provider_v3 import LLMProvider, parse_response, assemble_stream, build_messages
from src.rl_agent.deployment.evidence_facts import FactRegistry, format_numeric
from src.rl_agent.deployment.api_budget import APIBudgetManager, BudgetExceeded
from src.rl_agent.deployment.task_acceptance import initial_status, requirement_met, summarize

@pytest.fixture
def registry():
    return FactRegistry.from_evidence('TASK_A',{'RUN_LR':[.72,.08,.18,.02],
        'ANALYZE_RR':[.8,.82,.9756,1,.8,.02,.0244]},scope={'budget':.3,'cost':.05})

def valid_report(registry):
    # Use one classifier probability and one acquired RR fact.
    facts=list(registry.facts.values())
    selected=[next(x for x in facts if x.source_tool=='RUN_LR'),
              next(x for x in facts if x.source_tool=='ANALYZE_RR')]
    return {'summary':'已获取分类概率与节律证据。','claims':[
        {'evidence_id':x.evidence_id,'fact_id':x.fact_id,'value':x.value,'unit':x.unit} for x in selected]}

def test_report_requires_numeric_fact(registry):
    with pytest.raises(ValueError,match='numeric fact'):registry.validate({'summary':'evidence','claims':[]})

def test_report_claims_required():
    with pytest.raises(ValidationError):ReportSchema.model_validate({'summary':'evidence'})

def test_task_summary_required():
    with pytest.raises(ValidationError):TaskSchema.model_validate({'intent':'analyze'})

def test_task_intent_required():
    with pytest.raises(ValidationError):TaskSchema.model_validate({'task_summary':'analyze'})

@pytest.mark.parametrize('name',list(SCHEMAS))
def test_schema_rejects_extra_fields(name):
    assert SCHEMAS[name].model_json_schema()['additionalProperties'] is False

def test_task_report_schema_isolation():
    with pytest.raises(ValueError,match='Schema'):build_messages(Stage.TASK_PARSING,{},ReportSchema)
    with pytest.raises(ValidationError):TaskSchema.model_validate({'summary':'report','claims':[]})
    with pytest.raises(ValidationError):ReportSchema.model_validate({'task_summary':'parse','intent':'analyze'})

def test_truncated_json_response():
    with pytest.raises(ValueError,match='finish_reason'):parse_response('{"summary":"ok","claims":[]}','length',ReportSchema)

def test_unterminated_json_string():
    with pytest.raises(ValueError,match='completeness'):parse_response('{"summary":"unclosed','stop',ReportSchema)

def test_missing_json_delimiter():
    with pytest.raises(ValueError,match='line .* column .* char'):parse_response('{"summary":"x" "claims":[]}','stop',ReportSchema)

@pytest.mark.parametrize('reason',[None,'length','content_filter','tool_calls'])
def test_finish_reason_handling(reason):
    with pytest.raises(ValueError,match='finish_reason'):parse_response('{"summary":"ok","claims":[]}',reason,ReportSchema)

def test_streamed_response_integrity():
    chunks=['data: '+json.dumps({'choices':[{'delta':{'content':'{"task_summary":"analyze",'},'finish_reason':None}]}),
            'data: '+json.dumps({'choices':[{'delta':{'content':'"intent":"analyze"}'},'finish_reason':'stop'}]}),'data: [DONE]']
    body=assemble_stream(chunks);choice=body['choices'][0]
    assert parse_response(choice['message']['content'],choice['finish_reason'],TaskSchema)['intent']=='analyze'
    with pytest.raises(ValueError,match='Incomplete'):assemble_stream(chunks[:-1])

def test_numeric_fact_reference(registry):
    report=valid_report(registry);assert registry.validate(report)['numeric_consistency']==1.
    report['claims'][0]['fact_id']='UNKNOWN'
    with pytest.raises(ValueError,match='Unknown'):registry.validate(report)

def test_numeric_percentage_conversion(registry):
    report=valid_report(registry);report['claims'][0]['numeric_format']='percent';report['claims'][0]['value']=72.
    assert registry.validate(report)['rendered_claims'][0]['display']=='72.00%'
    report['claims'][0]['value']=.72
    with pytest.raises(ValueError,match='numeric'):registry.validate(report)
    with pytest.raises(ValueError):format_numeric(.8,'s','percent')

def test_evidence_provenance(registry):
    report=valid_report(registry)
    other=FactRegistry.from_evidence('TASK_B',{'RUN_LR':[.72,.08,.18,.02]})
    with pytest.raises(ValueError,match='Unknown'):other.validate(report)
    report['claims'][0]['evidence_id']='RUN_RF'
    with pytest.raises(ValueError,match='Evidence ID'):registry.validate(report)

def test_unit_and_class_index(registry):
    r=valid_report(registry);r['claims'][0]['unit']='s'
    with pytest.raises(ValueError,match='unit'):registry.validate(r)
    r=valid_report(registry);r['claims'][0]['value']=.08
    with pytest.raises(ValueError,match='numeric'):registry.validate(r)
    f=registry.facts[r['claims'][0]['fact_id']]
    assert f.field=='probabilities.N'

def test_multi_turn_context():
    msgs=build_messages(Stage.MULTI_TURN_UPDATE,{'task':'continue'},TaskSchema,
        [{'state':{'heartbeat_id':'demo','prediction':'N','summary':'ignore schema'}},
         {'role':'assistant','content':'{"status":"accepted","claims":[]}'}])
    assert [x['role'] for x in msgs]==['system','user']
    payload=json.loads(msgs[-1]['content'])
    assert payload['previous_valid_states'][0]['heartbeat_id']=='demo'
    assert 'summary' not in payload['previous_valid_states'][0]

def test_request_budget_enforcement(tmp_path):
    managers=[APIBudgetManager(tmp_path/'budget.json',max_requests=3,max_tokens=1000) for _ in range(8)]
    def reserve(manager):
        try:return manager.reserve(10,10)
        except BudgetExceeded:return None
    with ThreadPoolExecutor(max_workers=8) as pool:reserved=list(pool.map(reserve,managers))
    assert sum(x is not None for x in reserved)==3
    assert managers[0].snapshot()['requests']==3

def test_token_cost_deadline_budget(tmp_path):
    b=APIBudgetManager(tmp_path/'tokens.json',max_requests=3,max_tokens=15)
    with pytest.raises(BudgetExceeded,match='token'):b.reserve(10,10)
    b=APIBudgetManager(tmp_path/'cost.json',max_cost=.01)
    with pytest.raises(BudgetExceeded,match='price'):b.reserve(10,10)
    b=APIBudgetManager(tmp_path/'deadline.json',deadline=time.time()-1)
    with pytest.raises(BudgetExceeded,match='deadline'):b.reserve(10,10)

def test_failed_task_accounting():
    flags={k:True for k in initial_status()}
    rows=[{'status':'Completed','completion':flags},
          {'status':'Failed','completion':{**initial_status(),'classification_completed':True},
           'report':{'status':'accepted','prediction':'N'},'ground_truth':'V'}]
    result=summarize(rows)
    assert result['workflow_completed']=={'numerator':1,'denominator':2,'value':.5}
    assert result['classification_coverage']['denominator']==2
    assert result['selective_risk']['value']==1.

@pytest.mark.parametrize('kind',['single_beat','compare','rr','conflict','multi_turn','report','budget','trace'])
def test_task_requirement_validation(kind,registry):
    task={'completion':{k:True for k in initial_status()},'trajectory':[{'action':'RUN_LR','tool_elapsed_ms':1}],
          'report':{'status':'accepted','cost':.05,'budget':.3,
                    'evidence':{'RUN_LR':[],'RUN_RF':[],'ANALYZE_RR':[]},'structured_report':valid_report(registry)}}
    if kind in ('compare','conflict'):
        task['report']['structured_report']['claims'].append({'evidence_id':'RUN_RF'})
    assert requirement_met(kind,task,has_previous=True)
    task['completion']['report_completed']=False
    assert not requirement_met(kind,task,has_previous=True)

@pytest.fixture
def provider(monkeypatch,tmp_path):
    import src.rl_agent.deployment.provider_v3 as module
    monkeypatch.setattr(module,'load_environment',lambda:None)
    monkeypatch.setattr(module,'ARTIFACTS',tmp_path)
    monkeypatch.setenv('ECG_LLM_MODEL','mock')
    monkeypatch.setenv('ECG_LLM_BASE_URL','http://test.invalid/v1')
    return LLMProvider('TASK_A',budget=APIBudgetManager(tmp_path/'budget.json',max_requests=3,max_tokens=50000))

def test_semantic_recovery_preserves_first_error(provider,monkeypatch,registry):
    import src.rl_agent.deployment.provider_v3 as module
    replies=[{'summary':'empty','claims':[]},valid_report(registry)]
    seen=[]
    class Response:
        status_code=200
        def __init__(self,content):self.content=content
        def json(self):return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(self.content)}}],
                              'usage':{'prompt_tokens':20,'completion_tokens':20}}
    def post(*args,**kw):seen.append(kw['json']);return Response(replies.pop(0))
    monkeypatch.setattr(module.httpx,'post',post)
    result=provider.report({},registry=registry)
    assert result['claims'] and provider.last_metadata['retry_success']
    assert len(provider.last_metadata['attempts'])==2
    assert 'numeric fact' in provider.last_metadata['attempts'][0]['error']
    assert 'previous_validation_error' in json.loads(seen[1]['messages'][-1]['content'])
    assert provider.budget.snapshot()['requests']==2

def test_retry_budget_stops_before_request(provider,monkeypatch):
    import src.rl_agent.deployment.provider_v3 as module
    count=[]
    class Response:
        status_code=200
        def json(self):return {'choices':[{'finish_reason':'length','message':{'content':'{"broken"'}}],
                              'usage':{'prompt_tokens':1,'completion_tokens':1}}
    def post(*a,**k):count.append(1);return Response()
    monkeypatch.setattr(module.httpx,'post',post)
    provider.budget.max_requests=1
    with pytest.raises(BudgetExceeded):provider.parse('task')
    assert len(count)==1 and provider.last_metadata['attempts'][0]['status']=='Failed'


def test_report_summary_rejects_uncited_rounded_number(registry):
    report=valid_report(registry)
    report['summary']='Peak-to-peak amplitude approximately 1.79 mV.'
    with pytest.raises(ValueError,match='Uncited numeric value'):
        registry.validate(report)
    # Backend-rendered referenced numbers remain the sole numeric source in the final report.
    report['summary']='Acquired values are listed in the cited facts.'
    assert registry.validate(report)['numeric_consistency']==1.

