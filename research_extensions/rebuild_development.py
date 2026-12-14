"""Regenerate only the locked NSVF development pool from local PhysioNet files."""
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

from src.io import load_record
from src.preprocessing.extraction import extract_record
from src.preprocessing.filters import FilterConfig
from src.preprocessing.splitting import subject_id
from research_extensions.rhythm_fusion.src import data

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "research_extensions/rhythm_fusion"
EXPECTED = "84c34c5e843f9d120eb54a4c9632c7da9f84b1af016104fbfc73920beb5367e8"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def rebuild():
    source = ROOT / "data/processed/mitdb44_nsvf_v1"
    plan_file = source / "split_plan.json"
    plan = json.loads(plan_file.read_text("utf8"))
    audit = json.loads((BASE / "data/audit.json").read_text("utf8"))
    if digest(plan_file) != audit["locked_split_sha256"] or plan["protocol"]["seed"] != 20261027:
        raise ValueError("Locked patient plan mismatch")
    target = BASE / "data/development.npz"
    if target.exists() and digest(target) != EXPECTED:
        raise FileExistsError("Unexpected local development pool. Preserve and inspect it.")
    with tempfile.TemporaryDirectory(dir=BASE) as scratch:
        root = Path(scratch)
        raw = root / "data/mitdb"
        temp = root / source.relative_to(ROOT)
        temp.mkdir(parents=True)
        raw.mkdir()
        shutil.copyfile(plan_file, temp / plan_file.name)
        splits = {"train": [], "val": []}
        for entry in audit["record_audit"]:
            rid = entry["record_id"]
            subject = subject_id(rid)
            split = plan["subject_to_split"][subject]
            if split not in splits:
                raise ValueError("Forbidden patient")
            for ext in ("hea", "dat", "atr"):
                name = f"{rid}.{ext}"
                shutil.copyfile(ROOT / "data/mitdb" / name, raw / name)
            if digest(raw / f"{rid}.atr") != entry["atr_sha256"]:
                raise ValueError(f"Annotation mismatch for {rid}")
            record, _ = load_record(raw, rid)
            meta, waves, _, _, keep = extract_record(record, split, subject, FilterConfig(), tuple("NSVF"))
            if len(waves) != entry["aligned_samples"] or record.fs != 360:
                raise ValueError(f"Extraction mismatch for {rid}")
            splits[split].append((meta.loc[keep], waves))
        for split, rows in splits.items():
            meta = pd.concat([row[0] for row in rows])
            arrays = {key: meta[key].to_numpy(dtype=str)
                      for key in ("sample_id", "record_id", "subject_id", "original_label")}
            np.savez(temp / f"{split}.npz", X_filtered=np.concatenate([x[1] for x in rows])[:, None, :],
                     y=meta.target_label.to_numpy(dtype=np.int64),
                     annotation_sample=meta.annotation_sample.to_numpy(dtype=np.int64), **arrays)
        # Redirect every side product of the existing feature builder to scratch.
        previous = data.ROOT, data.BASE
        try:
            data.ROOT, data.BASE = root, root / "rhythm"
            arrays = data.build()
        finally:
            data.ROOT, data.BASE = previous
        candidate = root / "rhythm/data/development.npz"
        report = dict(sha256=digest(candidate), bytes=candidate.stat().st_size,
                      classes=np.bincount(arrays["label"]).tolist(),
                      arrays={k: [list(v.shape), str(v.dtype)] for k, v in arrays.items()})
        print(json.dumps(report))
        if report["sha256"] != EXPECTED:
            raise ValueError("Reconstructed data differs from the research fingerprint")
        if not target.exists():
            candidate.rename(target)


if __name__ == "__main__":
    rebuild()

