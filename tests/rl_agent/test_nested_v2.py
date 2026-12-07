import numpy as np
import pytest
from src.rl_agent.common import ARTIFACTS,read
from src.rl_agent.experiments.split_v2 import verify
from src.rl_agent.envs.ecg_analysis_env import CachedECGAnalysisEnv
from src.rl_agent.data.evidence_cache import EvidenceCache
from src.rl_agent.training.evaluation import metrics


def test_locked_patient_crossfit_and_F_support():
    for name in ('nsv','nsvf'):
        protocol=read(ARTIFACTS/'patient_splits'/f'{name}_nested_v2.json')
        assert verify(protocol)
        assert all(min(f['supports']['policy_train'])>0 for f in protocol['folds'])
        bad=read(ARTIFACTS/'patient_splits'/f'{name}_nested_v2.json')
        bad['folds'][0]['partitions']['policy_train'].append(bad['folds'][0]['partitions']['outer_evaluation'][0])
        with pytest.raises(ValueError):verify(bad)


def test_three_class_metrics_do_not_count_structural_F_channel():
    rows=[dict(label=i,prediction=i,accepted=True,probabilities=np.eye(4)[i].tolist(),cost=0.,tool_calls=1,episode_length=2,reward=1.,latency_ms=1.,estimated_tool_latency_ms=1.) for i in range(3)]
    result=metrics(rows,classes=('N','S','V'))
    assert result['macro_f1']==1. and 'F' not in result['per_class']
