from copy import deepcopy
from pathlib import Path
import numpy as np
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from research_extensions.experience.environment import ECGEnv, ACTIONS, Reward, rollout, vector, matches
from research_extensions.experience.policies import DQN, Policy
from research_extensions.experience.memory import Memory, Candidate, revise
from research_extensions.experience.discovery import DiscoveryTools, shuffled
from research_extensions.experience.statistics import metrics, paired_patient_test, holm
from research_extensions.experience.verification import validate


def row(label=1,patient='p1',beat='100:1'):
    return {'quality':.8,'probabilities':np.array([[.1,.9],[.2,.8],[.05,.95]]),'morphology':np.array([1.,.2,.3]),
            'rr':.75,'label':label,'patient_id':patient,'record_id':'100','beat_id':beat,'latency_ms':np.ones(3),'waveform':np.zeros(253)}


def candidate():
    return {'experience_id':'T1','experience_type':'early_stopping','description':'Empirical candidate for testing.',
            'conditions':[{'field':'lr.confidence','op':'ge','value':.8}], 'recommended_action':'predict_V',
            'alternative_actions':[],'failure_conditions':[],'validation_status':'active','version':1}


def test_no_unpurchased_predictions_or_labels():
    a,b=ECGEnv(row(0)),ECGEnv(row(1))
    assert a.observe()==b.observe() and len(vector(a.observe()))==23
    assert a.observe()['observed_predictions']=={}
    a.step('lr'); assert set(a.observe()['observed_predictions'])=={'lr'}
    assert not a.mask()[0]
    with pytest.raises(ValueError):a.step('lr')
    observed=a.observe(); observed['observed_predictions']['lr'][0]=99
    assert a.observe()['observed_predictions']['lr'][0]==.1


def test_termination_and_miss_penalty():
    env=ECGEnv(row()); _,r,done=env.step('predict_N');assert done and r< -3
    with pytest.raises(ValueError):env.step('predict_V')
    env=ECGEnv(row());_,r,_=env.step('abstain'); assert r<0 and env.state['cost']==.6
    env=ECGEnv(row())
    for a in ACTIONS[:5]:env.step(a)
    assert not env.mask()[:5].any();assert env.mask()[5:].all()


def test_memory_lifecycle_conflicts_and_hidden_conditions():
    e=candidate();env=ECGEnv(row());memory=Memory([e])
    assert memory.recommend(env.observe(),env.mask()) is None
    env.step('lr');assert memory.recommend(env.observe(),env.mask())['experience_id']=='T1'
    other={**e,'experience_id':'T2','recommended_action':'predict_N'}
    assert Memory([e,other]).recommend(env.observe(),env.mask()) is None
    assert Memory([e],disabled=['T1']).experiences==[]
    pending={**e,'validation_status':'pending_validation'}
    assert not Memory([pending]).experiences
    with pytest.raises(ValueError):revise([pending],'T1','active','test')
    bad={**e,'conditions':[{'field':'ground_truth','op':'eq','value':1}]}
    with pytest.raises(ValidationError):Candidate.model_validate(bad)


def test_paired_statistics_keep_abstentions_and_cluster_patients():
    a=[rollout(row(i%2,f'p{i//2}',f'100:{i}'),Policy('all',0),0) for i in range(8)]
    b=deepcopy(a)
    for t in b:t.update(final_prediction=None,abstained=True,correct=False)
    m=metrics(b);assert m['accuracy']==0 and m['coverage']==0 and m['abnormal_unresolved_rate']==1
    result=paired_patient_test(a,b,50,1);assert result['patient_count']==4
    assert result['accuracy']['ci95'][1]<=0
    with pytest.raises(ValueError):paired_patient_test(a,b[:-1])
    assert holm([.01,.04,.03])==pytest.approx([.03,.06,.06])


def test_tools_provenance_shuffle_and_verifier_separation(tmp_path):
    traces=[rollout(row(i%2,f'p{i}',f'100:{i}'),Policy('random',i),i) for i in range(8)]
    tools=DiscoveryTools(traces,'test',tmp_path)
    assert tools.call('inspect_dataset_schema',{})['trajectory_count']==8
    assert tools.call('query_trajectories',{'conditions':[{'field':'lr.confidence','op':'gt','value':.99}]})['sample_count']==0
    altered=shuffled(traces,3)
    assert sorted(t['total_reward'] for t in altered)==sorted(t['total_reward'] for t in traces)
    assert [t['actions'] for t in altered]==[t['actions'] for t in traces]
    with pytest.raises(ValueError): validate([], [row()], {0:Policy()}, ['p1'], {'bootstrap':10,'split_seed':0},tmp_path)


def test_dqn_learns_and_saves_real_interactions(tmp_path):
    p=DQN(5);before=deepcopy(p.network.state_dict())
    result=p.train([row()],100,tmp_path/'policy.pt')
    assert result['interactions']>=100
    assert any(not np.array_equal(before[k].numpy(),p.network.state_dict()[k].numpy()) for k in before)
    trace=rollout(row(),p,5);assert trace['termination_reason'] in ['classified','abstained']
    assert all(t['action'] not in t['state']['actions'] for t in trace['state_transitions'])


def test_api_empty_artifacts_and_sse(tmp_path,monkeypatch):
    monkeypatch.setenv('ECG_EXPERIENCE_OUTPUT',str(tmp_path))
    from fastapi import FastAPI
    from web.backend.experience_lab import create_experience_router
    app=FastAPI();app.include_router(create_experience_router());client=TestClient(app)
    assert client.get('/api/experience/overview').json()['trajectory_count']==0
    assert client.get('/api/experience/knowledge').json()=={'items':[]}
    assert client.get('/api/experience/knowledge/missing').status_code==404
    assert client.get('/api/experience/experiments/../../secret').status_code==404
    assert client.post('/api/experience/compare',json={'beat_id':'100:1'}).status_code==409
    assert client.get('/api/experience/events?once=true').status_code==200


def test_functional_reproducibility_uses_actions_and_coverage():
    from research_extensions.experience.independent import functional_agreement
    a=candidate();b={**a,'description':'Entirely different wording but identical behavior.'}
    env=ECGEnv(row());empty=env.observe();env.step('lr');observed=env.observe()
    result=functional_agreement([a],[b],[empty,observed])
    assert result['functional_agreement_on_union']==1 and result['coverage_union']==.5
    b={**b,'recommended_action':'predict_N'}
    assert functional_agreement([a],[b],[observed])['action_agreement_on_overlap']==0


def test_functional_reproducibility_excludes_illegal_advice_and_empty_agreement():
    from research_extensions.experience.independent import functional_agreement
    e={**candidate(),'conditions':[{'field':'quality','op':'ge','value':0.}], 'recommended_action':'lr'}
    env=ECGEnv(row());initial=env.observe();env.step('lr');observed=env.observe()
    assert functional_agreement([e],[e],[initial,observed])['coverage_union']==.5
    final_step={**initial,'step':5}
    assert functional_agreement([e],[e],[final_step])['coverage_union']==0
    empty=functional_agreement([],[],[initial])
    assert empty['functional_agreement_on_union'] is None and empty['both_covered']==0


def test_independent_extraction_distinguishes_blocked_failed_and_scientific_zero(tmp_path,monkeypatch):
    from research_extensions.experience import independent_supplement as study
    from research_extensions.experience.common import save
    def blocked(*args):
        save(tmp_path/'seed17-early/status.json',{'status':'blocked','reason':'Missing configuration'})
        return []
    monkeypatch.setattr(study,'discover',blocked)
    name,candidates,status=study.extract_task('seed17-early',[],tmp_path,6)
    assert status['status']=='blocked' and status['candidates'] is None and candidates==[]
    def failed(*args):
        save(tmp_path/'seed17-early/status.json',{'status':'failed','http_status':502,'error':'HTTPStatusError'})
        raise RuntimeError('Upstream failed')
    monkeypatch.setattr(study,'discover',failed)
    _,_,status=study.extract_task(name,[],tmp_path,6)
    assert status['http_status']==502 and status['candidates'] is None
    def successful_zero(*args):
        save(tmp_path/'seed17-early/status.json',{'status':'completed'})
        return []
    monkeypatch.setattr(study,'discover',successful_zero)
    _,_,status=study.extract_task(name,[],tmp_path,6)
    assert status['status']=='completed' and status['candidates']==0 and status['error'] is None


def test_training_resume_replays_identical_updates(tmp_path):
    import torch
    torch.set_num_threads(2)
    samples=[row(0,'p0','100:0'),row(1,'p1','100:1')]
    baseline=DQN(7);baseline.train(samples,80,tmp_path/'baseline.pt')
    interrupted=DQN(7);partial=interrupted.train(samples,80,tmp_path/'resume.pt',stop_after=23)
    assert partial['status']=='checkpointed' and not (tmp_path/'resume.pt').exists()
    continued=DQN(7);result=continued.train(samples,80,tmp_path/'resume.pt')
    assert result['resumed_from_episode']==23
    assert all(torch.equal(v,continued.network.state_dict()[k]) for k,v in baseline.network.state_dict().items())
    assert not (tmp_path/'resume.resume.pt').exists()


def test_auxiliary_state_uses_memory_without_labels():
    from torch import nn
    import torch
    p=DQN(1,auxiliary=True)
    p.network=nn.Linear(31,8,bias=False)
    with torch.no_grad():
        p.network.weight.zero_();p.network.weight[6,-2]=10.
    env=ECGEnv(row());state=env.observe();v=[0.]*8;v[6]=1.
    assert p.act_with_advice(state,env.mask(),v)==6
    assert np.allclose(p.values(state,[0.]*8),0)
