from ..common import ARTIFACTS, read, write
from ..data.evidence_cache import EvidenceCache
from ..data.patient_split import indices_for
from ..policies.supervised import fit
from .evaluation import evaluate


def main():
    c=EvidenceCache.load()
    greedy,supervised=fit(c)
    for path in ARTIFACTS.glob("suite_*/summary.json"):
        data=read(path)
        if data["status"]!="Completed":continue
        for name,policy in (("B07 Greedy Evidence",greedy),("B08 Supervised Utility",supervised)):
            if any(r["method"]==name for r in data["methods"]):continue
            m,rows,trajectories=evaluate(policy,c,indices_for(c,"outer_evaluation"),keep_trajectories=20)
            m.update(method=name,seed=42,status="Completed",protocol=data["protocol"])
            folder=path.parent/name.replace(" ","_")
            write(folder/"metrics.json",m);write(folder/"predictions.json",rows);write(folder/"trajectories.json",trajectories)
            data["methods"].append(m)
        data["planned"]=[s for s in data.get("planned",[]) if not s.startswith(("B07","B08"))]
        write(path,data)


if __name__=="__main__":main()
