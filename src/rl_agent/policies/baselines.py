import numpy as np


class FixedPolicy:
    def __init__(self, order=(0,), threshold=0.):
        self.order, self.threshold = order, threshold

    def select(self, obs, mask, info):
        for a in self.order:
            if mask[a]:
                return a
        p = info["state_summary"]["probabilities"]
        if mask[7] and max(p)>=self.threshold:return 7
        return 8 if mask[8] else 7 if mask[7] else int(np.flatnonzero(mask)[0])


class RulePolicy:
    def __init__(self, threshold=.85):
        self.threshold = threshold

    def select(self, obs, mask, info):
        p = info["state_summary"]["probabilities"]
        if mask[7] and max(p) >= self.threshold:
            return 7
        for a in (2, 0, 3, 4, 1):
            if mask[a]:
                return a
        return 8 if mask[8] else 7 if mask[7] else int(np.flatnonzero(mask)[0])


class RandomPolicy:
    def __init__(self, seed=42):
        self.rng = np.random.default_rng(seed)

    def select(self, obs, mask, info=None):
        return int(self.rng.choice(np.flatnonzero(mask)))


class GreedyPolicy:
    """Training-fitted one-step utility gains; never inspect hidden case outputs."""
    def __init__(self, regressors):
        self.regressors = regressors

    def select(self, obs, mask, info=None):
        q = np.array([m.predict(obs[None])[0] for m in self.regressors])
        return int(np.where(mask, q, -np.inf).argmax())
