"""Independently recompute patient-paired tests and variability summaries."""
import json
import numpy as np
import pandas as pd
from scipy.stats import rankdata, wilcoxon
from ..common import ARTIFACTS, sha256, write


def paired(a, b):
    d = np.asarray(a, dtype=float) - np.asarray(b, dtype=float)
    rng = np.random.default_rng(42)
    boot = np.mean(rng.choice(d, (5000, len(d)), replace=True), axis=1)
    nz = d[d != 0]
    if len(nz):
        p = float(wilcoxon(d, zero_method="wilcox", alternative="two-sided").pvalue)
        ranks = rankdata(np.abs(nz))
        effect = float(np.sum(np.sign(nz) * ranks) / ranks.sum())
    else:
        p, effect = 1.0, 0.0
    return {
        "patients": len(d),
        "mean_difference": float(d.mean()),
        "ci95": np.quantile(boot, [0.025, 0.975]).tolist(),
        "wilcoxon_p": p,
        "paired_rank_biserial": effect,
    }


def holm(values):
    order = np.argsort(values)
    out = np.zeros(len(values))
    previous = 0.0
    for rank, index in enumerate(order):
        previous = max(previous, min(1.0, values[index] * (len(values) - rank)))
        out[index] = previous
    return out.tolist()


def close(a, b, context):
    if isinstance(a, (list, tuple)):
        assert np.allclose(a, b, atol=1e-12, rtol=1e-10), (context, a, b)
    elif isinstance(a, (float, int)):
        assert np.isclose(a, b, atol=1e-12, rtol=1e-10), (context, a, b)
    else:
        assert a == b, (context, a, b)


def main():
    folder = ARTIFACTS / "formal_summary"
    patients = pd.read_csv(folder / "patient_results.csv")
    runs = pd.read_csv(folder / "method_outer_seed.csv")
    saved = json.loads((folder / "patient_statistics.json").read_text(encoding="utf-8"))
    expected = []
    for protocol in sorted(patients.protocol.unique()):
        subset = patients[patients.protocol == protocol]
        average = subset.groupby(["method", "patient"]).average_reward.mean().unstack("method")
        if "B04_Fusion" not in average:
            continue
        for method in average.columns:
            references = ["B04_Fusion"]
            if method.startswith("M_"):
                references += ["B03_CNN", "B08_Rule", "B09_Greedy", "B10_Supervised"]
            for reference in references:
                if reference not in average or method == reference:
                    continue
                valid = average[[method, reference]].dropna()
                if len(valid):
                    expected.append({
                        "protocol": protocol,
                        "method": method,
                        "reference": reference,
                        "estimand": "equal-patient task utility, seeds averaged within patient; patient CI excludes seed uncertainty",
                        **paired(valid[method], valid[reference]),
                    })
    adjusted = holm([r["wilcoxon_p"] for r in expected]) if expected else []
    for row, value in zip(expected, adjusted):
        row["holm_adjusted_p"] = value
    actual = saved.get("comparisons", [])
    assert len(actual) == len(expected), ("comparison_count", len(actual), len(expected))
    for want, got in zip(expected, actual):
        assert (want["protocol"], want["method"], want["reference"]) == (got["protocol"], got["method"], got["reference"])
        for key in ("patients", "mean_difference", "ci95", "wilcoxon_p", "paired_rank_biserial", "holm_adjusted_p"):
            close(want[key], got[key], (want["protocol"], want["method"], want["reference"], key))

    variability = json.loads((folder / "variability.json").read_text(encoding="utf-8"))
    recomputed = {}
    for (protocol, method), group in runs.groupby(["protocol", "method"]):
        seed_means = group.groupby("seed").mean_reward.mean()
        fold_means = group.groupby("outer_fold").mean_reward.mean()
        key = f"{protocol}/{method}"
        recomputed[key] = {
            "seed_sd": float(seed_means.std(ddof=0)),
            "outer_fold_sd": float(fold_means.std(ddof=0)),
            "completed_runs": len(group),
            "outer_folds": int(group.outer_fold.nunique()),
        }
    assert set(recomputed) == set(variability), "variability keys"
    for key, row in recomputed.items():
        for metric, value in row.items():
            close(value, variability[key][metric], (key, metric))

    write(folder / "independent_statistics_verification.json", {
        "status": "Completed",
        "verified_comparisons": len(expected),
        "verified_method_groups": len(recomputed),
        "input_sha256": {
            name: sha256(folder / name)
            for name in ("patient_results.csv", "method_outer_seed.csv", "patient_statistics.json", "variability.json")
        },
        "scope": "recomputed equal-patient paired bootstrap, Wilcoxon, rank-biserial effects, joint Holm correction, seed and fold variability; independent of aggregate_results implementation",
    })
    print(json.dumps({"status": "Completed", "comparisons": len(expected), "method_groups": len(recomputed)}))


if __name__ == "__main__":
    main()
