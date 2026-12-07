import numpy as np
import torch
from src.rl_agent.data.evidence_cache import EvidenceCache
from src.rl_agent.data.patient_split import indices_for
from src.rl_agent.experiments.batch_evaluation import evaluate_batch
from src.rl_agent.training.evaluation import evaluate
from src.rl_agent.policies.baselines import FixedPolicy,RulePolicy
from src.rl_agent.policies.dqn import NeuralPolicy,QNetwork


def test_vectorized_mdp_matches_reference_live_semantics():
    source=EvidenceCache.load()
    ids=indices_for(source,'outer_evaluation')[:50]
    net=QNetwork()
    with torch.no_grad():
        for p in net.parameters():p.zero_()
        net.head.bias[7]=10.;net.head.bias[2]=2.;net.head.bias[8]=-1.
    for policy in (FixedPolicy((3,4)),RulePolicy(),NeuralPolicy(net)):
        ma,a,_=evaluate(policy,source,ids)
        mb,b=evaluate_batch(policy,source,ids)
        assert [r['path'] for r in a]==[r['path'] for r in b]
        assert [r['prediction'] for r in a]==[r['prediction'] for r in b]
        for k in ('macro_f1','coverage','selective_risk','average_cost','average_reward'):
            assert ma[k]==mb[k] or np.isclose(ma[k],mb[k])
