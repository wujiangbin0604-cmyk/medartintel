import numpy as np
import torch


class ReplayBuffer:
    def __init__(self, capacity, obs_dim, seed=42):
        self.capacity, self.position, self.size = capacity, 0, 0
        self.rng = np.random.default_rng(seed)
        self.data = {"obs": np.empty((capacity, obs_dim), np.float32),
                     "next_obs": np.empty((capacity, obs_dim), np.float32),
                     "action": np.empty(capacity, np.int64), "reward": np.empty(capacity, np.float32),
                     "done": np.empty(capacity, bool), "next_mask": np.empty((capacity, 9), bool)}

    def add(self, obs, action, reward, next_obs, done, next_mask):
        for k, v in dict(obs=obs, action=action, reward=reward, next_obs=next_obs, done=done, next_mask=next_mask).items():
            self.data[k][self.position] = v
        self.position = (self.position+1) % self.capacity
        self.size = min(self.size+1, self.capacity)

    def sample(self, size):
        ids = self.rng.integers(self.size, size=size)
        return {k: torch.from_numpy(v[ids]) for k, v in self.data.items()}
