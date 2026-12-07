"""Development-only fitted evidence gains; inference consumes observed state only."""
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from ..common import ARTIFACTS
from ..data.patient_split import indices_for
from ..envs.ecg_analysis_env import CachedECGAnalysisEnv
from ..envs.observation_builder import summary


class FittedPolicy:
    def __init__(self, model, greedy=False):
        self.model,self.greedy=model,greedy

    def select(self, obs, mask, info):
        values=self.model.predict(obs[None])[0]
        if self.greedy:
            p=info["state_summary"]["probabilities"]
            if mask[7] and max(p)>=.85: return 7
            legal=mask.copy();legal[7:]=False
            if legal.any(): return int(np.where(legal,values,-np.inf).argmax())
            return 8
        return int(np.where(mask,values,-np.inf).argmax())


def fit(source, cases=1200):
    folder=ARTIFACTS/"baselines"
    folder.mkdir(parents=True,exist_ok=True)
    if (folder/"supervised.joblib").exists():
        return FittedPolicy(joblib.load(folder/"greedy.joblib"),True),FittedPolicy(joblib.load(folder/"supervised.joblib"))
    rng=np.random.default_rng(20261207)
    indices=indices_for(source,"policy_train")
    indices=rng.choice(indices,min(cases,len(indices)),replace=False)
    env=CachedECGAnalysisEnv(source,indices,training=False)
    states,utility,gains=[],[],[]
    for i in indices:
        obs,info=env.reset(options={"index":int(i)})
        for _ in range(7):
            mask=env.action_masks()
            label=source.label(i)
            current=summary(env.evidence)
            u,g=np.full(9,-10.),np.full(9,-10.)
            if mask[7]: u[7]=1. if current["prediction"]==label else -2.
            u[8]=-.3
            for a in np.flatnonzero(mask[:7]):
                e={**env.evidence,int(a):source.execute(i,int(a))}
                after=summary(e)
                stop=max(-.3,1. if after["prediction"]==label else -2.)
                u[a]=stop-env.costs[a]
                g[a]=((current["entropy"] if current["entropy"] is not None else np.log(4))-
                       (after["entropy"] if after["entropy"] is not None else np.log(4)))/env.costs[a]
            states.append(obs.copy());utility.append(u);gains.append(g)
            legal=np.flatnonzero(mask[:7])
            if not len(legal):break
            obs,_,_,_,info=env.step(int(rng.choice(legal)))
    models=[]
    for name,y in (("greedy",gains),("supervised",utility)):
        model=ExtraTreesRegressor(n_estimators=64,max_depth=12,min_samples_leaf=10,n_jobs=2,random_state=42)
        model.fit(np.array(states),np.array(y))
        joblib.dump(model,folder/f"{name}.joblib")
        models.append(model)
    return FittedPolicy(models[0],True),FittedPolicy(models[1])
