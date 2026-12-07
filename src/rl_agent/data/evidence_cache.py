from pathlib import Path
import numpy as np
from ..common import ARTIFACTS, ROOT, read, sha256


class EvidenceCache:
    def __init__(self, arrays, manifest):
        self.arrays, self.manifest = arrays, manifest
        self.groups = arrays["patient_group"]
        self.ids = arrays["heartbeat_id"]
        self.lookup = {str(v): i for i, v in enumerate(self.ids)}
        if len(self.lookup) != len(self.ids):
            raise ValueError("Duplicate heartbeat IDs")

    def __len__(self):
        return len(self.ids)

    def available(self, index, action):
        v = self.arrays[f"tool_{action}"][index]
        return bool(np.isfinite(v).any())

    def execute(self, index, action):
        return self.arrays[f"tool_{action}"][index].copy()

    def label(self, index):
        return int(self.arrays["label"][index])

    @classmethod
    def load(cls, folder=None, verify=True):
        folder = Path(folder or ARTIFACTS / "cache")
        manifest = read(folder / "manifest.json")
        if verify:
            if sha256(folder / "evidence.npz") != manifest["cache_sha256"]:
                raise ValueError("Evidence cache hash mismatch")
            for path, digest in manifest.get("local_model_hashes", {}).items():
                if sha256(folder / path) != digest:
                    raise ValueError("Local model manifest hash mismatch: " + path)
            for path, digest in manifest["checkpoint_hashes"].items():
                if sha256(ROOT / path) != digest:
                    raise ValueError("Checkpoint hash mismatch: " + path)
        with np.load(folder / "evidence.npz", allow_pickle=False) as z:
            source=cls({k: z[k].copy() for k in z.files}, manifest)
            source.folder=folder
            return source
