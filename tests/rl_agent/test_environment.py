import copy
import numpy as np
import pytest
from gymnasium.utils.env_checker import check_env
from src.rl_agent.data.evidence_cache import EvidenceCache
from src.rl_agent.data.patient_split import validate
from src.rl_agent.envs.ecg_analysis_env import CachedECGAnalysisEnv, LiveECGAnalysisEnv
from src.rl_agent.envs.observation_builder import OBSERVATION_DIM


@pytest.fixture
def source():
    arrays = {"patient_group": np.array(["a", "b"]), "heartbeat_id": np.array(["x", "y"]), "label": np.array([0,1])}
    for a in range(7):
        arrays[f"tool_{a}"] = np.array([[.9,.05,.03,.02], [.02,.92,.03,.03]], np.float32) if a in (0,1,2,4) else np.ones((2,7 if a == 3 else 4),np.float32)
    return EvidenceCache(arrays, {})


def test_gym_api(source):
    env = CachedECGAnalysisEnv(source)
    # The stock checker samples the full Discrete space and ignores the dynamic Action Mask.
    # Override only its probe sampler so every sampled action remains legal in the current state.
    def legal_sample(mask=None):
        legal = np.flatnonzero(env.action_masks())
        return int(env.np_random.choice(legal))
    env.action_space.sample = legal_sample
    check_env(env, skip_render_check=True)


def test_reveal_mask_reward_and_privacy(source):
    env = CachedECGAnalysisEnv(source)
    initial, info = env.reset(seed=42, options={"index":0})
    assert initial.shape == (OBSERVATION_DIM,)
    assert not info["action_mask"][4] and not info["action_mask"][7] and info["action_mask"][8]
    obs, reward, term, trunc, info = env.step(2)
    assert reward == -.02 and not term and not trunc
    assert not info["action_mask"][2] and info["action_mask"][7]
    assert set(info["evidence"]) == {"RUN_LR"}
    assert not np.array_equal(initial, obs)
    _, reward, term, _, info = env.step(7)
    assert reward == 1. and term and info["accepted"]
    assert env.trajectory[-1]["action_mask"][7]
    assert not any(env.trajectory[-1]["next_action_mask"])
    assert "label" not in str(info) and "ground_truth" not in str(info)
    with pytest.raises(RuntimeError):
        env.step(8)


def test_no_hidden_label_or_prediction_leak(source):
    other = copy.deepcopy(source)
    other.arrays["label"][:] = 3
    other.arrays["tool_4"][:] = [.1,.2,.3,.4]
    a,b = CachedECGAnalysisEnv(source), CachedECGAnalysisEnv(other)
    assert np.array_equal(a.reset(seed=1)[0], b.reset(seed=1)[0])
    assert np.array_equal(a.step(0)[0], b.step(0)[0])


def test_budget_and_prerequisite(source):
    env = CachedECGAnalysisEnv(source, budget=.02)
    env.reset()
    assert np.flatnonzero(env.action_masks()).tolist() == [2,8]
    with pytest.raises(ValueError): env.step(4)
    env.step(2)
    assert np.flatnonzero(env.action_masks()).tolist() == [7,8]
    assert env.step(8)[1] == -.3


def test_seed_and_case_pool(source):
    env = CachedECGAnalysisEnv(source, indices=[0])
    a,_ = env.reset(seed=123)
    b,_ = env.reset(seed=123)
    assert np.array_equal(a,b)
    with pytest.raises(ValueError): env.reset(options={"index":1})
    with pytest.raises(ValueError): validate({"train":["a"],"test":["a"]})


def test_cached_live_equivalence_and_live_label_barrier(source):
    a = CachedECGAnalysisEnv(source, training=False)
    class Live:
        groups = source.groups
        ids = source.ids
        def __len__(self): return len(source)
        def available(self,i,a): return source.available(i,a)
        def execute(self,i,a): return source.execute(i,a)
        def label(self,i): raise AssertionError("Live cannot read label")
    b = LiveECGAnalysisEnv(Live(), training=False)
    a.reset(seed=1); b.reset(seed=1)
    for action in (0,3,4,7):
        ra,rb = a.step(action),b.step(action)
        assert np.allclose(ra[0], rb[0]) and ra[1:] == rb[1:]
