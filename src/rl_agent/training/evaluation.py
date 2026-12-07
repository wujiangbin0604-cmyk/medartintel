import time
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, recall_score, confusion_matrix, precision_recall_fscore_support
from ..envs.ecg_analysis_env import CachedECGAnalysisEnv
from ..envs.reward import RewardConfig


def metrics(rows,classes=('N','S','V','F')):
    n = len(rows)
    accepted = [r for r in rows if r["accepted"]]
    result = {"sample_count": n, "accepted_count": len(accepted), "coverage": len(accepted)/n,
              "abstention_rate": 1-len(accepted)/n}
    correct = sum(r["accepted"] and r["prediction"] == r["label"] for r in rows)
    incorrect = len(accepted)-correct
    result.update(correct_acceptance=correct/n, incorrect_acceptance=incorrect/n,
                  selective_risk=incorrect/len(accepted) if accepted else None)
    if accepted:
        y = np.array([r["label"] for r in accepted])
        p = np.array([r["probabilities"] for r in accepted])[:,:len(classes)]
        pred = p.argmax(1)
        precision, recall, f1, support = precision_recall_fscore_support(y, pred, labels=range(len(classes)), zero_division=0)
        result.update(accuracy=float(accuracy_score(y, pred)), macro_f1=float(f1_score(y, pred, labels=range(len(classes)), average="macro", zero_division=0)),
                      balanced_accuracy=float(recall[support > 0].mean()), confusion_matrix=confusion_matrix(y, pred, labels=range(len(classes))).tolist(),
                      per_class={c: {"precision": float(precision[i]), "recall": float(recall[i]), "f1": float(f1[i]), "support": int(support[i])}
                                 for i, c in enumerate(classes)})
        confidence, errors = p.max(1), (pred != y).astype(float)
        order = np.argsort(-confidence, kind="stable")
        risks = np.cumsum(errors[order])/np.arange(1,len(y)+1)
        result["aurc_accepted"] = float(risks.mean())
        result["risk_coverage"] = [[float((j+1)/n), float(risks[j])] for j in np.unique(np.linspace(0,len(y)-1,min(50,len(y))).astype(int))]
        result["brier_accepted"] = float(np.mean(np.sum((p-np.eye(len(classes))[y])**2, axis=1)))
        ece = 0.
        for i in range(10):
            keep = (confidence >= i/10) & ((confidence <= 1.) if i == 9 else (confidence < (i+1)/10))
            if keep.any():
                ece += keep.mean()*abs(confidence[keep].mean()-(1-errors[keep]).mean())
        result["ece_accepted"] = float(ece)
    else:
        result.update(accuracy=None, macro_f1=None, balanced_accuracy=None, aurc_accepted=None,
                      risk_coverage=[], brier_accepted=None, ece_accepted=None, per_class={}, confusion_matrix=[])
    for key in ("cost", "tool_calls", "episode_length", "reward", "latency_ms", "estimated_tool_latency_ms"):
        values = [r[key] for r in rows if r[key] is not None]
        result[f"average_{key}"] = float(np.mean(values)) if values else None
    result["p50_latency_ms"] = float(np.median([r["latency_ms"] for r in rows]))
    result["p95_latency_ms"] = float(np.quantile([r["latency_ms"] for r in rows], .95))
    result["coverage_by_class"] = {c: {"n": sum(r["label"] == i for r in rows),
                                      "accepted": sum(r["accepted"] and r["label"] == i for r in rows)} for i,c in enumerate(classes)}
    return result


def evaluate(policy, source, indices, budget=.5, reward=None, keep_trajectories=0,env_config=None):
    config = reward or RewardConfig()
    env = CachedECGAnalysisEnv(source, indices, budget=budget, reward=config, training=False,**(env_config or {}))
    rows, trajectories = [], []
    for index in indices:
        obs, info = env.reset(options={"index": int(index)})
        start = time.perf_counter()
        while not env.done:
            a = policy.select(obs, env.action_masks(), info)
            obs, _, _, _, info = env.step(a)
        s = info["state_summary"]
        label = source.label(index)  # Only independent evaluation reads the label.
        row = {"heartbeat_id": str(source.ids[index]), "patient_group": str(source.groups[index]),
               "label": label, "prediction": s["prediction"], "probabilities": s["probabilities"],
               "accepted": info["accepted"], "cost": env.cost,
               "tool_calls": len(env.evidence), "episode_length": env.steps,
               "reward": config.terminal(s["prediction"], label, info["accepted"])-config.cost_lambda*env.cost,
               "latency_ms": (time.perf_counter()-start)*1000,
               "estimated_tool_latency_ms": sum(source.manifest.get("tool_latency", {}).get(str(a), {}).get("p50_ms", 0) for a in env.evidence),
               "path": [s["action"] for s in env.trajectory]}
        rows.append(row)
        if len(trajectories) < keep_trajectories:
            trajectories.append({**row, "steps": env.trajectory})
    classes=source.manifest.get('classes',('N','S','V','F'))
    result = metrics(rows,classes)
    result["patients"] = {g: metrics([r for r in rows if r["patient_group"] == g],classes) for g in sorted({r["patient_group"] for r in rows})}
    return result, rows, trajectories
