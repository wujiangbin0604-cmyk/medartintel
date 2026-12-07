import copy
import gymnasium as gym
import numpy as np
from gymnasium import spaces
from .action_registry import COSTS, NAMES
from .observation_builder import observation, summary, OBSERVATION_DIM
from .reward import RewardConfig


class CachedECGAnalysisEnv(gym.Env):
    """Finite evidence acquisition; budget is state, exhaustion leaves terminal choices.

    source.execute(index, action) is the only evidence entry point. Public info is
    label-free, including after termination. Training reads labels via source.label.
    """
    metadata = {"render_modes": []}

    def __init__(self, source=None, indices=None, budget=.5, reward=None, training=True,
                 patient_balanced=False, costs=None, disabled=(), sampling=None,
                 hide_features=(), class_reward_weights=None,observation_uncalibrated=False,cost_randomization=None):
        if source is None:
            from ..data.evidence_cache import EvidenceCache
            source = EvidenceCache.load()
        self.source = source
        self.indices = np.asarray(indices if indices is not None else np.arange(len(source)), dtype=int)
        if not len(self.indices) or budget <= 0:
            raise ValueError("Nonempty episode pool and positive budget required")
        self.initial_budget = float(budget)
        self.reward_config = reward or RewardConfig()
        self.training = training
        self.patient_balanced = patient_balanced
        self.sampling = sampling or ('patient' if patient_balanced else 'natural')
        if self.sampling not in ('natural','patient','class','patient_class'):
            raise ValueError('Unknown episode sampler')
        if not training and self.sampling in ('class','patient_class'):
            raise ValueError('Label-based sampling is training-only')
        self.hide_features = np.asarray(hide_features,dtype=int)
        self.class_reward_weights = class_reward_weights
        self.observation_uncalibrated=observation_uncalibrated
        if observation_uncalibrated and not hasattr(source,'raw_arrays'):
            with np.load(source.folder/'uncalibrated.npz',allow_pickle=False) as z:
                source.raw_arrays={k:z[k].copy() for k in z.files}
        self.costs = tuple(costs or COSTS)
        if len(self.costs) != 9 or any(not np.isfinite(c) or c < 0 for c in self.costs):
            raise ValueError("Nine finite nonnegative costs required")
        self.base_costs=self.costs;self.cost_randomization=cost_randomization
        if cost_randomization is not None:
            if not training or len(cost_randomization)!=2 or not 0<cost_randomization[0]<=cost_randomization[1]:
                raise ValueError('Positive cost-randomization interval is training-only')
        self.disabled = set(disabled)
        self.action_space = spaces.Discrete(9)
        self.observation_space = spaces.Box(-np.inf, np.inf, (OBSERVATION_DIM,), np.float32)
        self.done = True
        self.groups = {g: self.indices[np.asarray(source.groups)[self.indices] == g]
                       for g in np.unique(np.asarray(source.groups)[self.indices])}
        self.class_pools = {}
        self.patient_class_pools = {}
        if self.sampling in ('class','patient_class'):
            for i in self.indices:
                self.class_pools.setdefault(source.label(i),[]).append(i)
            self.class_pools = {k:np.asarray(v) for k,v in self.class_pools.items()}
            if self.sampling=='patient_class':
                for label,pool in self.class_pools.items():
                    self.patient_class_pools[label]={g:pool[np.asarray(source.groups)[pool]==g]
                                                    for g in np.unique(np.asarray(source.groups)[pool])}

    def action_masks(self):
        m = np.zeros(9, dtype=bool)
        if self.done:
            return m
        for a in range(7):
            m[a] = (a not in self.evidence and a not in self.disabled and
                    self.costs[a] <= self.remaining + 1e-8 and self.source.available(self.index, a))
        m[4] &= 3 in self.evidence
        m[7] = 7 not in self.disabled and summary(self.evidence)["prediction"] is not None
        m[8] = 8 not in self.disabled
        return m

    def _observation(self):
        evidence=self.evidence
        if self.observation_uncalibrated:
            evidence={a:self.source.raw_arrays[f'tool_{a}'][self.index] if a in (0,1,2,4) else v for a,v in evidence.items()}
        obs=observation(evidence, self.remaining, self.initial_budget, self.steps, self.cost, self.costs)
        obs[self.hide_features]=0.
        return obs

    def _info(self):
        return {"action_mask": self.action_masks().tolist(), "state_summary": summary(self.evidence),
                "evidence": {NAMES[a]: [float(x) if np.isfinite(x) else None for x in v] for a, v in self.evidence.items()},
                "remaining_budget": self.remaining, "accumulated_cost": self.cost,
                "elapsed_steps": self.steps, "termination_reason": self.reason,
                "accepted": self.reason == "accepted"}

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        fixed = (options or {}).get("index")
        if fixed is not None and int(fixed) not in self.indices:
            raise ValueError("Fixed case outside permitted patient pool")
        if fixed is None and self.sampling in ('class','patient_class'):
            label=int(self.np_random.choice(sorted(self.class_pools)))
            pool=self.class_pools[label]
            if self.sampling=='patient_class':
                group=self.np_random.choice(list(self.patient_class_pools[label]))
                pool=self.patient_class_pools[label][group]
            fixed=self.np_random.choice(pool)
        if fixed is None and self.sampling=='patient':
            g = self.np_random.choice(list(self.groups))
            fixed = self.np_random.choice(self.groups[g])
        self.index = int(fixed if fixed is not None else self.np_random.choice(self.indices))
        if self.cost_randomization is not None:
            multiplier=self.np_random.uniform(*self.cost_randomization,size=7)
            self.costs=tuple(map(float,np.asarray(self.base_costs[:7])*multiplier))+(0.,0.)
        self.evidence, self.trajectory = {}, []
        self.steps, self.cost = 0, 0.
        self.remaining, self.done, self.reason = self.initial_budget, False, None
        return self._observation(), self._info()

    def step(self, action):
        if self.done:
            raise RuntimeError("Episode completed; reset before step")
        if not self.action_space.contains(action) or not self.action_masks()[action]:
            raise ValueError("Action unavailable under evidence, prerequisite or budget mask")
        action = int(action)
        before, mask = self._observation(), self.action_masks().tolist()
        self.steps += 1
        reward = 0.
        if action < 7:
            self.evidence[action] = np.asarray(self.source.execute(self.index, action), np.float32).copy()
            self.cost += self.costs[action]
            self.remaining = max(0., self.initial_budget - self.cost)
            reward = -self.reward_config.cost_lambda * self.costs[action]
        else:
            self.done = True
            self.reason = "accepted" if action == 7 else "abstained"
            if self.training:
                reward = self.reward_config.terminal(summary(self.evidence)["prediction"],
                                                     self.source.label(self.index), action == 7)
                if action==7 and self.class_reward_weights is not None:
                    reward*=self.class_reward_weights[self.source.label(self.index)]
        obs, info = self._observation(), self._info()
        row = {"step": self.steps, "state": before.tolist(), "next_state": obs.tolist(),
               "action": NAMES[action], "action_id": action, "action_mask": mask, **copy.deepcopy(info)}
        row["next_action_mask"] = row["action_mask"]
        row["action_mask"] = mask
        if self.training:
            row["reward"] = float(reward)
        self.trajectory.append(row)
        return obs, float(reward), self.done, False, info


class LiveECGAnalysisEnv(CachedECGAnalysisEnv):
    """Same transition implementation; supply a tool source executing real inference."""
