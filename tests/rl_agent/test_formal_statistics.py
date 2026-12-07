import numpy as np
from src.rl_agent.data.evidence_cache import EvidenceCache
from src.rl_agent.experiments.counterfactual import oracle_values,oracle_batch_rows
from src.rl_agent.experiments.evaluate_nested import selective_rows
from src.rl_agent.experiments.expected_dp import fit_expected
from src.rl_agent.envs.observation_builder import observation
from src.rl_agent.envs.action_registry import COSTS


def test_selective_utility_recomputed_after_rejection():
    rows=[{'accepted':True,'probabilities':[.6,.4,0,0],'prediction':0,'label':0,'cost':.1,'reward':.9}]
    assert np.isclose(selective_rows(rows,.7)[0]['reward'],-.4)
    assert selective_rows(rows,.7)[0]['accepted'] is False


def test_vectorized_full_information_oracle_equals_scalar_dp():
    source=EvidenceCache.load();ids=np.arange(20)
    result=oracle_batch_rows(source,ids,batch_size=7)
    for i,row in zip(ids,result):
        _,actions=oracle_values(source,int(i));bits=0;path=[]
        while True:
            action=int(actions[bits].argmax());path.append(action)
            if action>=7:break
            bits|=1<<action
        assert row['path']==path
        assert np.isclose(row['oracle_return'],actions[0].max())


def test_expected_mdp_uses_observed_state_and_has_finite_values():
    source=EvidenceCache.load();model=fit_expected(source,np.arange(5))
    x=observation({},.5,.5,0,0,COSTS)[None]
    q=model.predict(x)
    assert q.shape==(1,9) and np.isfinite(q).all()
    assert q[0,8]==-.3
