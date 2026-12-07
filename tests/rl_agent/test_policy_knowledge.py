import numpy as np
import torch
from src.rl_agent.data.evidence_cache import EvidenceCache
from src.rl_agent.experiments.analyze_policy_v2 import states,InterventionNetwork
from src.rl_agent.experiments.batch_evaluation import evaluate_batch
from src.rl_agent.policies.dqn import QNetwork,NeuralPolicy


def fixture_source(fusion_correct):
    arrays={'patient_group':np.array(['fit','fit','test','test']),'heartbeat_id':np.array(['a','b','c','d']),'label':np.ones(4,dtype=int)}
    for a in range(7):
        if a in (0,1,2,4):
            p=[.70,.28,.01,.01]
            if a==4 and fusion_correct:p=[.03,.95,.01,.01]
            arrays[f'tool_{a}']=np.tile(p,(4,1)).astype(np.float32)
        else:arrays[f'tool_{a}']=np.ones((4,7 if a==3 else 4),np.float32)
    return EvidenceCache(arrays,{'classes':list('NSVF'),'cache_sha256':'fixture','protocol':{'partitions':{'policy_train':['fit'],'outer_evaluation':['test']}}})


def test_future_tool_outcome_changes_probe_target_without_entering_observed_state(tmp_path):
    a=states(fixture_source(False),tmp_path/'a');b=states(fixture_source(True),tmp_path/'b')
    rows=a['sequence']=='0@0.5'
    assert np.array_equal(a['X'][rows],b['X'][rows])
    assert np.all(a['targets'][rows,1]==0) and np.all(b['targets'][rows,1]==1)
    assert not set(a['patient'][a['role']==0])&set(a['patient'][a['role']==1])


def test_intervention_zero_dose_preserves_rollouts_and_positive_dose_changes_real_tool_choice():
    source=fixture_source(True);net=QNetwork()
    with torch.no_grad():
        for p in net.parameters():p.zero_()
        net.head.bias[0]=2.;net.head.bias[7]=1.;net.head.bias[8]=-.5;net.head.weight[3,0]=10.
    direction=np.zeros(256);direction[0]=1.;center=np.zeros(256)
    baseline,rows=evaluate_batch(NeuralPolicy(net),source,np.arange(4))
    zero,zero_rows=evaluate_batch(NeuralPolicy(InterventionNetwork(net,direction,center,1.,'activation',0.)),source,np.arange(4))
    changed,changed_rows=evaluate_batch(NeuralPolicy(InterventionNetwork(net,direction,center,1.,'activation',1.)),source,np.arange(4))
    assert [r['path'] for r in rows]==[r['path'] for r in zero_rows]
    assert baseline['average_reward']==zero['average_reward']
    assert all(r['path']==['ANALYZE_RR','RUN_CNN','ACCEPT'] for r in changed_rows)
    assert np.isclose(changed['average_cost']-baseline['average_cost'],.03)
