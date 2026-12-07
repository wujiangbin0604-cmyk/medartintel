import numpy as np
from src.rl_agent.data.evidence_cache import EvidenceCache
from src.rl_agent.experiments.counterfactual import oracle_values
from src.rl_agent.experiments.full_baselines import vector_oracle,joint_weights,training_data,fit_expected_full
from src.rl_agent.envs.observation_builder import observation
from src.rl_agent.envs.action_registry import COSTS


def test_full_baseline_oracle_matches_scalar_and_weights_match_episode_prior():
    source=EvidenceCache.load();ids=np.arange(20);tables=vector_oracle(source,ids)
    for j,index in enumerate(ids):
        _,expected=oracle_values(source,int(index))
        for subset in tables:assert np.allclose(tables[subset][j],expected[subset])
    weights=joint_weights(source,ids);labels=source.arrays['label'][ids]
    assert np.isclose(weights.mean(),1.)
    for k in set(labels):assert np.isclose(weights[labels==k].sum(),len(ids)/len(set(labels)))


def test_every_training_case_has_initial_and_observable_subset_targets():
    source=EvidenceCache.load();source.manifest['classes']=list('NSVF');ids=np.arange(20)
    x,q,gain,weight=training_data(source,ids)
    assert x.shape==(80,82) and q.shape==gain.shape==(80,9)
    assert np.isfinite(x).all() and np.isfinite(q).all() and np.isfinite(gain).all()
    assert np.all(x[np.arange(20)*4,62:69]==0)
    model=fit_expected_full(source,ids)
    assert np.isfinite(model.predict(observation({},.5,.5,0,0,COSTS)[None])).all()
