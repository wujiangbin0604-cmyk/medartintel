"""Build real evidence, refitting LR/RF on fixed base-fit patients only."""
import argparse
import time
import joblib
import numpy as np
import torch
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from ..common import ROOT, ARTIFACTS, read, write, sha256
from .patient_split import protocol
from .tools import ModelTools, signal_features
from research_extensions.rhythm_fusion.src.data import load, transform
from research_extensions.rhythm_fusion.src.models import make_model, forward


def build(folder=None):
    folder = folder or ARTIFACTS / "cache"
    if (folder / "manifest.json").exists():
        from .evidence_cache import EvidenceCache
        return EvidenceCache.load(folder)
    folder.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(2)
    data = load()
    base = ROOT / "research_extensions/rhythm_fusion/results/cv_cpu_v1"
    split = protocol(read(base / "folds.json"))
    write(folder / "protocol.json", split)
    fit = np.isin(data["subject_group"], split["partitions"]["base_fit"])
    models, arrays = {}, {}
    scaler = None
    for action, name in ((0, "A0"), (4, "A2")):
        path = base / f"fold0/seed20261118/{name}/best.pt"
        entry = next(m for m in read(base / "model_registry.json")["models"] if m["fold"] == 0 and m["model"] == name)
        if sha256(path) != entry["sha256"]:
            raise ValueError("V6 registry hash mismatch")
        bundle = torch.load(path, map_location="cpu", weights_only=True)
        scaler = bundle["scaler"]
        x, r = transform(data["waveform"], data["rhythm_features"], data["rhythm_valid_mask"], scaler)
        net = make_model(name)
        net.load_state_dict(bundle["state_dict"])
        net.eval()
        out = []
        with torch.inference_mode():
            for start in range(0, len(x), 1024):
                out.append(forward(net, name, torch.from_numpy(x[start:start+1024]), torch.from_numpy(r[start:start+1024])).softmax(1).numpy())
        arrays[f"tool_{action}"] = np.concatenate(out)
        models[name] = {"path": path.relative_to(ROOT).as_posix(), "sha256": sha256(path)}
        print(f"Computed real {name}: {len(x)} beats", flush=True)
    x = ((data["waveform"].reshape(len(fit), -1) - scaler["wave_mean"]) / scaler["wave_std"]).astype(np.float32)
    # Models and their preprocessing are private V7 artifacts, not V6 replacements.
    estimators = {"lr": make_pipeline(StandardScaler(), LogisticRegression(max_iter=300, class_weight="balanced", random_state=42)),
                  "rf": RandomForestClassifier(n_estimators=100, max_depth=18, min_samples_leaf=2,
                       class_weight="balanced_subsample", random_state=42, n_jobs=2)}
    for name, action in (("lr", 2), ("rf", 1)):
        estimator = estimators[name]
        if (folder / f"{name}.joblib").exists():
            estimator = joblib.load(folder / f"{name}.joblib")
        else:
            estimator.fit(x[fit], data["label"][fit])
            joblib.dump(estimator, folder / f"{name}.joblib")
        arrays[f"tool_{action}"] = estimator.predict_proba(x).astype(np.float32)
        models[name] = {"path": f"{name}.joblib", "sha256": sha256(folder / f"{name}.joblib"),
                        "fit_patients": split["partitions"]["base_fit"]}
        print(f"Computed real {name}", flush=True)
    arrays["tool_3"] = np.where(data["rhythm_valid_mask"], data["rhythm_features"], np.nan)
    features = [signal_features(w) for w in data["waveform"]]
    arrays["tool_5"] = np.stack([v[1] for v in features])
    arrays["tool_6"] = np.stack([v[0] for v in features])
    arrays.update(patient_group=data["subject_group"], heartbeat_id=data["sample_id"],
                  record_id=data["record_id"], annotation_sample=data["annotation_sample"], label=data["label"])
    write(folder / "models.json", models)
    tools = ModelTools(folder)
    timings, max_error = {}, {}
    rng = np.random.default_rng(42)
    cases = rng.choice(len(fit), 20, replace=False)
    for action in range(7):
        elapsed, errors = [], []
        for i in cases:
            start = time.perf_counter()
            v = tools.execute(data["waveform"][i], data["rhythm_features"][i], data["rhythm_valid_mask"][i], action)
            elapsed.append(1000 * (time.perf_counter()-start))
            errors.append(float(np.nanmax(np.abs(v - arrays[f"tool_{action}"][i]))))
        timings[str(action)] = {"p50_ms": float(np.median(elapsed)), "p95_ms": float(np.quantile(elapsed, .95)), "n": len(cases)}
        max_error[str(action)] = max(errors)
    if max(max_error.values()) > 2e-5:
        raise ValueError("Cache/live mismatch: " + str(max_error))
    np.savez_compressed(folder / "evidence.npz", **arrays)
    manifest = {"version": 1, "samples": len(fit), "patient_groups": len(set(data["subject_group"])),
                "protocol": split, "classes": ["N", "S", "V", "F"], "tool_latency": timings,
                "cache_live_max_absolute_error": max_error,
                "local_model_hashes": {name: sha256(folder / name) for name in ("lr.joblib", "rf.joblib", "models.json")},
                "source_sha256": sha256(ROOT / "research_extensions/rhythm_fusion/data/development.npz"),
                "checkpoint_hashes": {m["path"]: m["sha256"] for m in (models["A0"], models["A2"])},
                "cache_sha256": sha256(folder / "evidence.npz")}
    write(folder / "manifest.json", manifest)
    from .evidence_cache import EvidenceCache
    return EvidenceCache(arrays, manifest)


if __name__ == "__main__":
    build()
