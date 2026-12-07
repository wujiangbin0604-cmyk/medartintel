"""Fit optional temperatures on separate calibration patients; never retrofit policies."""
import numpy as np
from scipy.optimize import minimize_scalar
from scipy.special import softmax
from ..common import ARTIFACTS,write
from ..data.evidence_cache import EvidenceCache
from ..data.patient_split import indices_for


def apply_temperature(probabilities,temperature):
    return softmax(np.log(np.maximum(probabilities,1e-12))/temperature,axis=-1)


def run():
    source=EvidenceCache.load()
    indices=indices_for(source,"calibration")
    labels=source.arrays["label"][indices]
    tools={}
    for action in (0,1,2,4):
        p=source.arrays[f"tool_{action}"][indices]
        def loss(log_t):
            calibrated=apply_temperature(p,np.exp(log_t))
            return float(-np.log(np.maximum(calibrated[np.arange(len(labels)),labels],1e-12)).mean())
        fitted=minimize_scalar(loss,bounds=(-3,3),method='bounded')
        tools[str(action)]={"temperature":float(np.exp(fitted.x)),"nll_before":loss(0.),"nll_after":float(fitted.fun)}
    write(ARTIFACTS/"analysis/calibration.json",{"status":"Completed","patients":source.manifest["protocol"]["partitions"]["calibration"],
          "sample_count":len(labels),"class_support":np.bincount(labels,minlength=4).tolist(),"tools":tools,
          "applied_to_current_policies":False,"scope":"candidate transform only; deploy with a new calibrated-cache policy version after retraining"})


if __name__=="__main__":run()
