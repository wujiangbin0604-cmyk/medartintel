import numpy as np


def protocol(folds, seed=20261207):
    base = folds[0]
    groups = np.random.default_rng(seed).permutation(sorted(base["evaluation"]["subjects"])).tolist()
    parts = {"base_fit": base["fit"]["subjects"], "base_stop": base["stop"]["subjects"],
             "base_calibration_legacy": base["calibration"]["subjects"],
             "policy_train": groups[:4], "policy_validation": groups[4:5],
             "calibration": groups[5:6], "outer_evaluation": groups[6:]}
    validate(parts)
    return {"version": "v7-feasibility-fold0-v1", "seed": seed, "partitions": parts,
            "scope": "retrospective single-base-fold feasibility; not new blind or external validation",
            "decision": "arithmetic mean of acquired model probabilities in N/S/V/F order",
            "original_test_opened": False}


def validate(parts):
    sets = [set(v) for v in parts.values()]
    if any(not s for s in sets) or any(a & b for i, a in enumerate(sets) for b in sets[i+1:]):
        raise ValueError("Patient partitions must be nonempty and disjoint")


def indices_for(source, split):
    return np.flatnonzero(np.isin(source.groups, source.manifest["protocol"]["partitions"][split]))
