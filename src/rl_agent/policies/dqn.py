import math
import numpy as np
import torch
from torch import nn
from ..envs.observation_builder import OBSERVATION_DIM


def masked_argmax(q, mask):
    if not torch.all(mask.any(-1)):
        raise ValueError("Cannot select action from an empty mask")
    return q.masked_fill(~mask, -torch.inf).argmax(-1)


def quantile_loss(prediction, target):
    delta = target[:, None, :] - prediction[:, :, None]
    absolute = delta.abs()
    huber = torch.where(absolute <= 1., .5 * delta.square(), absolute - .5)
    tau = (torch.arange(prediction.shape[1], device=prediction.device) + .5) / prediction.shape[1]
    return ((tau[None, :, None] - (delta.detach() < 0).float()).abs() * huber).mean()


class QNetwork(nn.Module):
    def __init__(self, obs_dim=OBSERVATION_DIM, actions=9, quantiles=1, dueling=False):
        super().__init__()
        self.quantiles, self.actions, self.dueling = quantiles, actions, dueling
        self.features = nn.Sequential(nn.Linear(obs_dim, 256), nn.ReLU(), nn.Linear(256, 256), nn.ReLU())
        self.head = nn.Linear(256, actions * quantiles)
        if dueling:
            self.value = nn.Linear(256, quantiles)

    def forward(self, x):
        h = self.features(x)
        a = self.head(h).reshape(-1, self.actions, self.quantiles)
        return self.value(h)[:, None] + a - a.mean(1, keepdim=True) if self.dueling else a


def action_values(z, risk="mean", tau=.2):
    if risk == "mean":
        return z.mean(-1)
    if not 0 < tau <= 1:
        raise ValueError("Risk tau must be in (0,1]")
    if risk == "quantile":
        return z[..., min(z.shape[-1]-1, int(tau * z.shape[-1]))]
    if risk != "cvar":
        raise ValueError("Unknown risk criterion")
    n = z.shape[-1]
    weights = torch.clamp(tau * n - torch.arange(n, device=z.device), 0, 1)
    return (z * weights).sum(-1) / weights.sum()


@torch.no_grad()
def target_distribution(online, target, next_obs, next_mask, rewards, done, gamma, double=True, risk="mean", tau=.2):
    # Terminal masks are empty. Supply a dummy action solely for indexing, then zero bootstrap.
    safe_mask = next_mask.clone()
    safe_mask[done, 8] = True
    selected = masked_argmax(action_values((online if double else target)(next_obs), risk, tau), safe_mask)
    z = target(next_obs)[torch.arange(len(selected), device=selected.device), selected]
    return rewards[:, None] + gamma * (~done)[:, None] * z


class NeuralPolicy:
    def __init__(self, model, risk="mean", tau=.2):
        self.model, self.risk, self.tau = model.eval(), risk, tau

    def values(self, obs):
        with torch.inference_mode():
            z = self.model(torch.as_tensor(obs, dtype=torch.float32)[None])
            return action_values(z, self.risk, self.tau)[0].numpy(), z[0].numpy()

    def select(self, obs, mask, info=None):
        q, _ = self.values(obs)
        return int(np.where(mask, q, -np.inf).argmax())

    @classmethod
    def load(cls, path):
        b = torch.load(path, map_location="cpu", weights_only=True)
        m = QNetwork(**b["network"])
        m.load_state_dict(b["state_dict"])
        policy=cls(m, b.get("risk", "mean"), b.get("tau", .2))
        from ..common import sha256
        policy.checkpoint_sha256=sha256(path)
        policy.checkpoint_step=b.get('step')
        policy.training_risk=b.get('risk','mean')
        policy.training_tau=b.get('tau',.2)
        return policy
