import numpy as np
from src.rl_agent.policies.baselines import FixedPolicy
from web.backend.task_scope import ScopedLiveECGAnalysisEnv
from src.rl_agent.deployment.provider_v2 import ClaimSchema
import pytest


class Source:
    groups=np.array(['live']);ids=np.array(['live'])
    def __len__(self):return 1
    def available(self,index,action):return True
    def execute(self,index,action):return np.array([.97,.01,.01,.01]) if action in (0,1,2,4) else np.ones(7 if action==3 else 4)
    def label(self,index):raise AssertionError('Expert class must not be accessible')


def test_required_evidence_blocks_early_stopping_but_keeps_real_policy_selection():
    env=ScopedLiveECGAnalysisEnv(Source(),budget=.5,required_tools=['RUN_RF']);policy=FixedPolicy((0,))
    obs,info=env.reset(seed=42)
    assert not env.action_masks()[7] and not env.action_masks()[8]
    while not env.done:
        obs,_,_,_,info=env.step(policy.select(obs,env.action_masks(),info))
    assert env.scope()['satisfied'] and 1 in env.evidence
    assert np.isclose(env.evidence[0][0],.97)


def test_insufficient_budget_allows_honest_abstention_and_fusion_dependency():
    env=ScopedLiveECGAnalysisEnv(Source(),budget=.02,required_tools=['RUN_FUSION'])
    env.reset(seed=42)
    assert env.action_masks()[8] and not env.scope()['feasible']
    env.step(8)
    assert not env.scope()['satisfied'] and env.cost==0
    assert env.scope()['required_tools']==['ANALYZE_RR','RUN_FUSION']


def test_nonfinite_generated_numeric_claims_are_rejected():
    for value in (float('nan'),float('inf')):
        with pytest.raises(ValueError):ClaimSchema(evidence_id='RUN_CNN[0]',value=value)
