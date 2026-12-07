import numpy as np
from .action_registry import DIMS, PREDICTORS


def decision(evidence):
    p = [np.asarray(evidence[a], float) for a in PREDICTORS if a in evidence]
    return np.mean(p, axis=0) if p else None


def summary(evidence):
    p = decision(evidence)
    if p is None:
        return {"probabilities": None, "prediction": None, "entropy": None, "margin": None, "disagreement": None}
    ps = np.stack([evidence[a] for a in PREDICTORS if a in evidence])
    entropy = float(-np.sum(p * np.log(np.maximum(p, 1e-12))))
    top = np.sort(p)
    return {"probabilities": p.tolist(), "prediction": int(p.argmax()), "entropy": entropy,
            "margin": float(top[-1] - top[-2]), "disagreement": float(np.mean(np.var(ps, axis=0)))}


def observation(evidence, budget, initial_budget, steps, cost, costs):
    values, masks = [], []
    for a, dim in enumerate(DIMS):
        v = np.asarray(evidence.get(a, np.full(dim, np.nan)), np.float32)
        masks.extend(np.isfinite(v).astype(float))
        values.extend(np.nan_to_num(v, nan=0., posinf=0., neginf=0.))
    s = summary(evidence)
    stats = [s[k] if s[k] is not None else 0. for k in ("entropy", "margin", "disagreement")]
    # All values are observable; no identifiers, labels, or future tool outputs.
    return np.asarray(values + masks + [float(a in evidence) for a in range(7)] + stats +
                      [budget / initial_budget, steps / 9., cost / initial_budget] + list(costs[:7]), np.float32)


OBSERVATION_DIM = 2 * sum(DIMS) + 7 + 3 + 3 + 7
