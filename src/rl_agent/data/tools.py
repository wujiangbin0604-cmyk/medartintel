"""The single execution adapter used by cache building and live actions."""
import joblib
import numpy as np
import torch
from ..common import ROOT, ARTIFACTS, read, sha256
from research_extensions.rhythm_fusion.src.data import transform
from research_extensions.rhythm_fusion.src.models import make_model, forward


def signal_features(wave):
    x = np.asarray(wave, float).reshape(-1)
    rms = np.sqrt(np.mean(x*x))
    morphology = np.array([np.ptp(x), rms, np.max(x), np.min(x)], np.float32)
    quality = np.array([np.std(np.diff(x)), np.mean(np.abs(np.diff(x)) < 1e-6),
                        np.mean(np.abs(x) > 5.), np.mean((x-x.mean())**2)], np.float32)
    return morphology, quality


class ModelTools:
    def __init__(self, folder=None):
        self.folder = folder or ARTIFACTS / "cache"
        self.manifest = read(self.folder / "models.json")
        self.neural = {}
        for a, name in ((0, "A0"), (4, "A2")):
            spec = self.manifest[name]
            path = ROOT / spec["path"]
            if sha256(path) != spec["sha256"]:
                raise ValueError("Neural checkpoint hash mismatch")
            b = torch.load(path, weights_only=True, map_location="cpu")
            model = make_model(name)
            model.load_state_dict(b["state_dict"])
            model.eval()
            self.neural[a] = (model, b, name)
        for name in ("lr", "rf"):
            if sha256(self.folder / f"{name}.joblib") != self.manifest[name]["sha256"]:
                raise ValueError("Traditional checkpoint hash mismatch")
        self.lr = joblib.load(self.folder / "lr.joblib")
        self.rf = joblib.load(self.folder / "rf.joblib")

    def execute(self, wave, rr, rr_mask, action):
        wave = np.asarray(wave, np.float32).reshape(1, 1, 253)
        if action in (0, 4):
            model, bundle, name = self.neural[action]
            x, r = transform(wave, np.asarray(rr)[None], np.asarray(rr_mask)[None], bundle["scaler"])
            with torch.inference_mode():
                return forward(model, name, torch.from_numpy(x), torch.from_numpy(r)).softmax(1).numpy()[0]
        if action in (1, 2):
            scaler = self.neural[0][1]["scaler"]
            x = ((wave.reshape(1, -1) - scaler["wave_mean"]) / scaler["wave_std"]).astype(np.float32)
            return (self.rf if action == 1 else self.lr).predict_proba(x)[0].astype(np.float32)
        if action == 3:
            return np.where(rr_mask, rr, np.nan).astype(np.float32)
        morphology, quality = signal_features(wave)
        return quality if action == 5 else morphology


class LiveSource:
    def __init__(self, tools, wave, rr, rr_mask, patient="live", heartbeat="live"):
        self.tools, self.wave, self.rr, self.rr_mask = tools, wave, rr, rr_mask
        self.groups, self.ids = np.array([patient]), np.array([heartbeat])

    def __len__(self):
        return 1

    def available(self, index, action):
        return action != 3 or bool(np.any(self.rr_mask))

    def execute(self, index, action):
        return self.tools.execute(self.wave, self.rr, self.rr_mask, action)

    def label(self, index):
        raise RuntimeError("Live tools have no expert label access")


class LazyLiveSource(LiveSource):
    def __init__(self,tools,wave,rr_getter,rr_available,patient='live',heartbeat='live'):
        super().__init__(tools,wave,np.full(7,np.nan,np.float32),np.zeros(7,np.float32),patient,heartbeat)
        self.rr_getter,self.rr_available=rr_getter,rr_available
    def available(self,index,action):return action!=3 or self.rr_available
    def execute(self,index,action):
        if action==3:self.rr,self.rr_mask=self.rr_getter()
        return super().execute(index,action)
