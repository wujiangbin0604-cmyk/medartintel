"""Descriptive common-state consistency, patient-held-out probes and interventions."""
import argparse
from itertools import combinations
import numpy as np
import torch
from scipy.special import softmax
from scipy.spatial.distance import jensenshannon
from scipy.stats import spearmanr
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, balanced_accuracy_score
from sklearn.decomposition import PCA
from ..common import ARTIFACTS, write
from ..data.evidence_cache import EvidenceCache
from ..data.patient_split import indices_for
from ..envs.ecg_analysis_env import CachedECGAnalysisEnv
from ..policies.dqn import NeuralPolicy
from ..training.evaluation import evaluate


def state_bank(source, split, cases=400, seed=90210):
    rng=np.random.default_rng(seed)
    indices=indices_for(source,split)
    indices=rng.choice(indices,min(cases,len(indices)),replace=False)
    env=CachedECGAnalysisEnv(source,indices,training=False)
    x,masks,targets,groups=[],[],[],[]
    for index in indices:
        obs,info=env.reset(options={"index":int(index)})
        # Label-blind generation, same reachable states for every compared policy.
        for _ in range(7):
            s=info["state_summary"]
            if s["prediction"] is not None:
                x.append(obs.copy());masks.append(env.action_masks());groups.append(str(source.groups[index]))
                targets.append(int(s["prediction"] != source.label(index)))
            available=np.flatnonzero(env.action_masks()[:7])
            if not len(available): break
            obs,_,_,_,info=env.step(int(rng.choice(available)))
    return np.array(x),np.array(masks),np.array(targets),groups


def cka(a,b):
    a=a-a.mean(0);b=b-b.mean(0)
    return float(np.linalg.norm(a.T@b)**2 / max(1e-12,np.linalg.norm(a.T@a)*np.linalg.norm(b.T@b)))


def run(steps=25000):
    torch.set_num_threads(2)
    source=EvidenceCache.load()
    x,mask,y,groups=state_bank(source,"outer_evaluation")
    train_x,_,train_y,_=state_bank(source,"policy_train",cases=800)
    output=ARTIFACTS/"analysis"
    consistency,representations,interventions=[],[],[]
    for algorithm in ("dqn","double_dqn","dueling_double_dqn","qr_dqn"):
        policies=[]
        for seed in (42,123,2026,3407,9527):
            path=ARTIFACTS/"runs"/f"{algorithm}_seed{seed}_{steps}"/"best.pt"
            if path.is_file(): policies.append((seed,NeuralPolicy.load(path)))
        values=[]
        for seed,policy in policies:
            with torch.inference_mode():
                z=policy.model(torch.from_numpy(x))
                q=z.mean(-1).numpy()
            p=softmax(np.where(mask,q,-1e9),axis=1)
            values.append((seed,q,p,p.argmax(1)))
        for a,b in combinations(values,2):
            overlap=[]
            for qa,qb,m in zip(a[1],b[1],mask):
                k=min(3,int(m.sum()))
                aa=np.argsort(np.where(m,qa,-np.inf))[-k:]
                bb=np.argsort(np.where(m,qb,-np.inf))[-k:]
                overlap.append(len(set(aa)&set(bb))/k)
            ranks=[spearmanr(qa[m],qb[m]).statistic for qa,qb,m in zip(a[1],b[1],mask) if m.sum()>1]
            consistency.append({"algorithm":algorithm,"seed_a":a[0],"seed_b":b[0],
                "states":len(x),"action_agreement":float(np.mean(a[3]==b[3])),
                "top3_overlap":float(np.mean(overlap)),"js_divergence":float(np.mean(jensenshannon(a[2],b[2],axis=1)**2)),
                "q_rank_correlation":float(np.nanmean(ranks))})
        if not policies: continue
        seed,policy=policies[0]
        torch.manual_seed(seed)
        from ..policies.dqn import QNetwork
        random_model=QNetwork(quantiles=policy.model.quantiles,dueling=policy.model.dueling)
        feature_sets={"raw_input":(train_x,x)}
        with torch.inference_mode():
            for name,model in (("trained",policy.model),("random",random_model)):
                feature_sets[name]=(model.features(torch.from_numpy(train_x)).numpy(),model.features(torch.from_numpy(x)).numpy())
        trained_probe=None
        if len(set(train_y))>1 and len(set(y))>1:
            for name,(a,b) in feature_sets.items():
                probe=make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,class_weight="balanced",random_state=42))
                probe.fit(a,train_y)
                p=probe.predict_proba(b)[:,1]
                representations.append({"algorithm":algorithm,"seed":seed,"features":name,"task":"current_model_error",
                    "train_states":len(train_y),"test_states":len(y),"test_patients":sorted(set(groups)),
                    "auc":float(roc_auc_score(y,p)),"balanced_accuracy":float(balanced_accuracy_score(y,p>=.5)),
                    "cka_to_raw":cka(b,x)})
                if name=="trained": trained_probe=probe
        h=feature_sets["trained"][1]
        coordinates=PCA(n_components=2).fit_transform(h)
        write(output/f"{algorithm}_pca.json",{"coordinates":coordinates[:1000].tolist(),"error_target":y[:1000].tolist(),"patients":groups[:1000]})
        if trained_probe is not None:
            direction=trained_probe[-1].coef_[0]/trained_probe[0].scale_
            direction=direction/max(np.linalg.norm(direction),1e-12)
            rng=np.random.default_rng(42)
            random_direction=rng.normal(size=len(direction));random_direction/=np.linalg.norm(random_direction)
            # Equal-norm directions and symmetric doses. Descriptive; no concept existence claim.
            cases=indices_for(source,"outer_evaluation")
            cases=np.random.default_rng(42).choice(cases,min(300,len(cases)),replace=False)
            for name,d in (("probe_direction",direction),("random_direction",random_direction)):
                for alpha in (-1.,0.,1.):
                    shift=torch.tensor(d,dtype=torch.float32)*alpha
                    handle=policy.model.features.register_forward_hook(lambda module,inputs,out:out+shift)
                    try:
                        result,rows,_=evaluate(policy,source,cases)
                    finally: handle.remove()
                    frequencies={a:float(np.mean([a in r["path"] for r in rows])) for a in ("ANALYZE_RR","RUN_FUSION","ACCEPT","ABSTAIN")}
                    interventions.append({"algorithm":algorithm,"seed":seed,"direction":name,"alpha":alpha,
                         "action_episode_frequency":frequencies,"metrics":result})
    protocol={"common_states":len(x),"state_generation":"label-blind random legal acquisition",
              "train_patients":source.manifest["protocol"]["partitions"]["policy_train"],
              "test_patients":source.manifest["protocol"]["partitions"]["outer_evaluation"],
              "limitations":"single base fold, one probe target, only seed42 representation study; repeated states are not independent patients"}
    write(output/"policy-consistency.json",{"status":"Completed","protocol":protocol,"results":consistency})
    write(output/"representation-analysis.json",{"status":"Completed","protocol":protocol,"results":representations,
          "interventions":interventions,"claim":"predictive correlation and descriptive intervention only; no established strategy concept"})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--steps",type=int,default=25000)
    run(parser.parse_args().steps)
