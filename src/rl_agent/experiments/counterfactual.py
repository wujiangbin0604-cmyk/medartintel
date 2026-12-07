"""Finite subset dynamic programming; label-aware oracle is evaluation-only."""
import numpy as np
from ..envs.action_registry import COSTS,PREDICTORS
from ..envs.observation_builder import observation,summary


def reachable(bits):
    return not bits&16 or bool(bits&8)


def oracle_values(source,index,budget=.5,alpha=2.,beta=.3,lam=1.):
    evidence={a:source.execute(index,a) for a in range(7)}
    label=source.label(index);values={};actions={}
    for bits in range(127,-1,-1):
        if not reachable(bits):continue
        acquired={a:evidence[a] for a in range(7) if bits&(1<<a)}
        cost=sum(COSTS[a] for a in acquired)
        if cost>budget+1e-8:continue
        s=summary(acquired);q=np.full(9,-np.inf)
        q[8]=-beta
        if s['prediction'] is not None:q[7]=1. if s['prediction']==label else -alpha
        for a in range(7):
            nxt=bits|(1<<a)
            if nxt==bits or not reachable(nxt) or nxt not in values:continue
            q[a]=-lam*COSTS[a]+values[nxt]
        actions[bits]=q;values[bits]=float(q.max())
    return values,actions


def oracle_rows(source,indices,budget=.5):
    rows=[]
    for index in indices:
        _,actions=oracle_values(source,int(index),budget)
        bits=0;path=[]
        while True:
            action=int(actions[bits].argmax());path.append(action)
            if action>=7:break
            bits|=1<<action
        rows.append({'heartbeat_id':str(source.ids[index]),'oracle_return':float(actions[0].max()),
                     'path':path,'accepted':action==7,'scope':'complete per-case information; unavailable to deployable policies'})
    return rows


def oracle_batch_rows(source,indices,budget=.5,batch_size=2048):
    """Exact same label-aware DP as oracle_values, vectorized over cases."""
    rows=[]
    for start in range(0,len(indices),batch_size):
        ids=np.asarray(indices[start:start+batch_size]);n=len(ids);y=source.arrays['label'][ids]
        values={};best={};available=np.stack([np.isfinite(source.arrays[f'tool_{a}'][ids]).any(1) for a in range(7)],axis=1)
        for bits in range(127,-1,-1):
            if not reachable(bits):continue
            subset=[a for a in range(7) if bits&(1<<a)];cost=sum(COSTS[a] for a in subset)
            if cost>budget+1e-8:continue
            q=np.full((n,9),-np.inf);q[:,8]=-.3
            predictors=[a for a in subset if a in PREDICTORS]
            if predictors:
                p=np.mean([source.arrays[f'tool_{a}'][ids] for a in predictors],axis=0)
                q[:,7]=np.where(p.argmax(1)==y,1.,-2.)
            for action in range(7):
                nxt=bits|(1<<action)
                if nxt==bits or nxt not in values:continue
                q[:,action]=np.where(available[:,action],-COSTS[action]+values[nxt],-np.inf)
            best[bits]=q.argmax(1);values[bits]=q.max(1)
        for j,index in enumerate(ids):
            bits=0;path=[]
            while True:
                action=int(best[bits][j]);path.append(action)
                if action>=7:break
                bits|=1<<action
            predictors=[a for a in range(7) if bits&(1<<a) and a in PREDICTORS]
            prediction=int(np.mean([source.arrays[f'tool_{a}'][index] for a in predictors],axis=0).argmax()) if predictors else None
            rows.append({'heartbeat_id':str(source.ids[index]),'patient_group':str(source.groups[index]),
                'label':int(y[j]),'prediction':prediction,'oracle_return':float(values[0][j]),'path':path,
                'accepted':action==7,'scope':'complete per-case information; unavailable to deployable policies'})
    return rows


def training_state_targets(source,indices,budget=.5,states_per_beat=8,seed=42):
    rng=np.random.default_rng(seed);x=[];targets=[];entropy_gains=[]
    for index in indices:
        values,actions=oracle_values(source,int(index),budget)
        subsets=sorted(actions)
        if len(subsets)>states_per_beat:subsets=rng.choice(subsets,states_per_beat,replace=False)
        for bits in subsets:
            e={a:source.execute(index,a) for a in range(7) if bits&(1<<a)}
            cost=sum(COSTS[a] for a in e);s=summary(e)
            x.append(observation(e,budget-cost,budget,len(e),cost,COSTS))
            targets.append(np.where(np.isfinite(actions[bits]),actions[bits],-5.))
            gains=np.full(9,-5.)
            for a in range(7):
                if np.isfinite(actions[bits][a]):
                    after=summary({**e,a:source.execute(index,a)})
                    gains[a]=((s['entropy'] if s['entropy'] is not None else np.log(len(source.manifest['classes'])))-
                              (after['entropy'] if after['entropy'] is not None else np.log(len(source.manifest['classes']))))/COSTS[a]
            entropy_gains.append(gains)
    return np.array(x),np.array(targets),np.array(entropy_gains)
