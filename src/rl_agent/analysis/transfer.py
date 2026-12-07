"""Freeze policies, perturb actual signals and recompute all professional tools."""
import numpy as np
import torch
from ..common import ARTIFACTS, write
from ..data.evidence_cache import EvidenceCache
from ..data.patient_split import indices_for
from ..data.tools import ModelTools, signal_features
from ..policies.baselines import RulePolicy,FixedPolicy
from ..policies.dqn import NeuralPolicy
from ..training.evaluation import evaluate
from research_extensions.rhythm_fusion.src.data import load,transform
from research_extensions.rhythm_fusion.src.models import forward


def perturb(wave,kind,seed=42):
    rng=np.random.default_rng(seed);x=wave.copy();t=np.arange(253)/360.
    if kind.startswith("gaussian"):
        x+=rng.normal(0,float(kind.split(":")[1]),x.shape).astype(np.float32)
    elif kind=="baseline": x+=.15*np.sin(2*np.pi*.5*t)[None,None,:]
    elif kind=="powerline": x+=.05*np.sin(2*np.pi*50*t)[None,None,:]
    elif kind=="dropout": x[:,:,120:138]=0
    elif kind=="amplitude": x*=.5
    elif kind not in ("clean","rr_missing"): raise ValueError(kind)
    return x


def run(steps=25000):
    torch.set_num_threads(2)
    source=EvidenceCache.load();data=load();tools=ModelTools()
    ids=indices_for(source,"outer_evaluation")
    ids=np.random.default_rng(42).choice(ids,min(400,len(ids)),replace=False)
    policies=[("CNN",FixedPolicy((0,))),("Fusion",FixedPolicy((3,4))),("Rule",RulePolicy())]
    for algorithm in ("dqn","double_dqn","qr_dqn"):
        path=ARTIFACTS/"runs"/f"{algorithm}_seed42_{steps}"/"best.pt"
        if path.is_file():policies.append((algorithm,NeuralPolicy.load(path)))
    results=[]
    for kind in ("clean","gaussian:0.02","gaussian:0.05","gaussian:0.1","baseline","powerline","dropout","amplitude","rr_missing"):
        wave=perturb(data["waveform"][ids],kind)
        rr=data["rhythm_features"][ids].copy();mask=data["rhythm_valid_mask"][ids].copy()
        if kind=="rr_missing": mask[:]=0;rr[:]=np.nan
        arrays={k:v[ids].copy() for k,v in source.arrays.items() if not k.startswith("tool_")}
        for action,(model,bundle,name) in tools.neural.items():
            x,r=transform(wave,rr,mask,bundle["scaler"])
            with torch.inference_mode(): arrays[f"tool_{action}"]=forward(model,name,torch.from_numpy(x),torch.from_numpy(r)).softmax(1).numpy()
        scaler=tools.neural[0][1]["scaler"]
        x=((wave.reshape(len(ids),-1)-scaler["wave_mean"])/scaler["wave_std"]).astype(np.float32)
        arrays["tool_1"]=tools.rf.predict_proba(x).astype(np.float32)
        arrays["tool_2"]=tools.lr.predict_proba(x).astype(np.float32)
        arrays["tool_3"]=np.where(mask,rr,np.nan)
        f=[signal_features(w) for w in wave]
        arrays["tool_5"]=np.stack([v[1] for v in f]);arrays["tool_6"]=np.stack([v[0] for v in f])
        shifted=EvidenceCache(arrays,source.manifest)
        for name,policy in policies:
            result,_,_=evaluate(policy,shifted,np.arange(len(ids)))
            results.append({"condition":kind,"policy":name,"metrics":result})
    write(ARTIFACTS/"analysis/transfer-results.json",{"status":"Completed","scope":"frozen-policy real-signal perturbation; held-out patients; 400 label-blind cases",
          "results":results,"external_dataset":"Planned","few_shot":"Planned","from_scratch_transfer":"Planned",
          "limitations":"window-level disturbances, not continuous-signal filtering or R-peak detection robustness"})


if __name__=="__main__":run()
