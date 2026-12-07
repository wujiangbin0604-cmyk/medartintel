"""Run a declared budget across five seeds; evaluate frozen selections once."""
import argparse
from pathlib import Path
import numpy as np
from ..common import ARTIFACTS, write, read, sha256
from ..data.evidence_cache import EvidenceCache
from ..data.patient_split import indices_for
from ..policies.dqn import NeuralPolicy
from ..policies.baselines import FixedPolicy, RulePolicy, RandomPolicy
from .train import train
from .evaluation import evaluate

SEEDS = [42,123,2026,3407,9527]
ALGORITHMS = ["dqn","double_dqn","dueling_double_dqn","qr_dqn"]


def run(steps):
    cache = EvidenceCache.load()
    output = ARTIFACTS / f"suite_{steps}"
    output.mkdir(parents=True, exist_ok=True)
    protocol = {"steps": steps,"seeds": SEEDS,"algorithms": ALGORITHMS,"budget": .5,
                "cache_sha256": cache.manifest["cache_sha256"],"scope":"retrospective feasibility, single base fold",
                "outer_sampling":"all beats, natural distribution; two held-out patient groups",
                "checkpoint_selection":"validation utility only; outer never used for selection"}
    if (output / "protocol.json").exists() and read(output / "protocol.json") != protocol:
        raise ValueError("Protocol changed")
    write(output / "protocol.json",protocol)
    for algorithm in ALGORITHMS:
        for seed in SEEDS:
            folder = ARTIFACTS / "runs" / f"{algorithm}_seed{seed}_{steps}"
            if not (folder / "result.json").exists():
                train(cache,folder,algorithm,steps,seed)
    methods = [("B01 CNN Only",FixedPolicy((0,)),None),
               ("B02 Fixed Fusion",FixedPolicy((3,4)),None),
               ("B03 Multi-model",FixedPolicy((0,1,2,3,4)),None),
               ("B04 All Tools",FixedPolicy((0,1,2,3,4,5,6)),None),
               ("B05 Random",RandomPolicy(42),42),("B06 Confidence Rule",RulePolicy(),None)]
    for algorithm in ALGORITHMS:
        for seed in SEEDS:
            folder = ARTIFACTS / "runs" / f"{algorithm}_seed{seed}_{steps}"
            methods.append((algorithm,NeuralPolicy.load(folder/"best.pt"),seed))
            if algorithm == "qr_dqn":
                risk = NeuralPolicy.load(folder/"best.pt")
                risk.risk, risk.tau = "cvar", .2
                methods.append(("risk_sensitive_qr_dqn",risk,seed))
    rows=[]
    for method, policy, seed in methods:
        slug = method.replace(" ","_") + (f"_seed{seed}" if seed is not None else "")
        path = output / slug
        if (path / "metrics.json").exists():
            result = read(path/"metrics.json")
        else:
            result,predictions,trajectories = evaluate(policy,cache,indices_for(cache,"outer_evaluation"),keep_trajectories=20)
            result.update(method=method,seed=seed,status="Completed",protocol=protocol,
                          latency_scope="cache interaction and policy; estimated_tool_latency_ms separately measures actual tools")
            write(path/"predictions.json",predictions)
            write(path/"trajectories.json",trajectories)
            write(path/"metrics.json",result)
        rows.append(result)
        write(output/"summary.json",{"status":"Running","methods":rows,"protocol":protocol})
        print(f"Evaluated {slug}: utility={result['average_reward']:.4f} coverage={result['coverage']:.4f}",flush=True)
    write(output/"summary.json",{"status":"Completed","methods":rows,"protocol":protocol,
           "planned":["B07 Greedy","B08 Cost-sensitive supervised","B09 LLM","multi-outer-fold confirmation",
                      "reward sensitivity","external zero/few-shot","causal representation intervention"]})


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--steps",type=int,default=25000)
    run(p.parse_args().steps)
