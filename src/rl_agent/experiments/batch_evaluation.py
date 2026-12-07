"""Vectorized execution of the same finite evidence MDP for natural-distribution CV."""
import time
from pathlib import Path
import numpy as np
import torch
from ..envs.action_registry import DIMS,PREDICTORS,COSTS,NAMES
from ..policies.dqn import NeuralPolicy,action_values
from ..policies.baselines import FixedPolicy,RulePolicy,RandomPolicy
from ..training.evaluation import metrics
from ..envs.reward import RewardConfig
from ..common import write


def observe(evidence,executed,remaining,budget,steps,cost,costs,hide=()):
    n=len(executed);values=[];finite=[]
    for a in range(7):
        v=np.asarray(evidence[a],np.float32)
        present=executed[:,a,None]&np.isfinite(v)
        values.append(np.where(present,v,0.));finite.append(present.astype(np.float32))
    ps=np.stack([evidence[a] for a in PREDICTORS],axis=1)
    available=executed[:,PREDICTORS];count=available.sum(1)
    p=np.sum(ps*available[:,:,None],axis=1)/np.maximum(count[:,None],1)
    entropy=-np.sum(p*np.log(np.maximum(p,1e-12)),axis=1)
    ordered=np.sort(p,axis=1);margin=ordered[:,-1]-ordered[:,-2]
    variance=np.sum((ps-p[:,None,:])**2*available[:,:,None],axis=1)/np.maximum(count[:,None],1)
    disagreement=variance.mean(1)
    obs=np.concatenate(values+finite+[executed.astype(np.float32),np.stack([entropy,margin,disagreement],axis=1),
         np.stack([remaining/budget,steps/9.,cost/budget],axis=1),np.broadcast_to(np.asarray(costs[:7]),(n,7))],axis=1).astype(np.float32)
    if len(hide):obs[:,hide]=0.
    return obs,p,count,entropy


def select(policy,obs,mask,p,count,rng,forced=False):
    if isinstance(policy,NeuralPolicy):
        with torch.inference_mode():q=action_values(policy.model(torch.from_numpy(obs)),policy.risk,policy.tau).numpy()
        return np.where(mask,q,-np.inf).argmax(1),q
    n=len(obs);chosen=np.full(n,8,dtype=int)
    if isinstance(policy,RandomPolicy):return np.where(mask,rng.random(mask.shape),-1).argmax(1),None
    if hasattr(policy,'model') and hasattr(policy.model,'predict'):
        q=policy.model.predict(obs)
        if not getattr(policy,'greedy',False):return np.where(mask,q,-np.inf).argmax(1),q
        legal=mask.copy();legal[:,7:]=False
        chosen=np.where(legal,q,-np.inf).argmax(1);chosen[~legal.any(1)]=8
        chosen[(count>0)&(p.max(1)>=.85)]=7
    elif isinstance(policy,FixedPolicy):
        accept=(count>0)&(p.max(1)>=policy.threshold);chosen[accept]=7
        for action in reversed(policy.order):chosen[mask[:,action]]=action
    elif isinstance(policy,RulePolicy):
        for action in reversed((2,0,3,4,1)):chosen[mask[:,action]]=action
        chosen[(count>0)&(p.max(1)>=policy.threshold)]=7
    else:
        raise TypeError('Policy needs a registered batch adapter')
    invalid=~mask[np.arange(n),chosen]
    chosen[invalid&mask[:,7]]=7
    invalid=~mask[np.arange(n),chosen]
    chosen[invalid]=mask[invalid].argmax(1)
    return chosen,None


def evaluate_batch(policy,source,indices,budget=.5,reward=None,env_config=None,force_classification=False,batch_size=2048,seed=42,trace_folder=None):
    reward=reward or RewardConfig();config=env_config or {};costs=np.array(config.get('costs',COSTS))
    disabled=config.get('disabled',());hide=config.get('hide_features',())
    if config.get('observation_uncalibrated') and not hasattr(source,'raw_arrays'):
        with np.load(source.folder/'uncalibrated.npz',allow_pickle=False) as z:source.raw_arrays={k:z[k].copy() for k in z.files}
    rng=np.random.default_rng(seed);rows=[]
    if trace_folder is not None:
        trace_folder=Path(trace_folder);trace_folder.mkdir(parents=True,exist_ok=True)
    for start in range(0,len(indices),batch_size):
        ids=np.asarray(indices[start:start+batch_size]);n=len(ids);t=time.perf_counter()
        evidence={a:source.arrays[f'tool_{a}'][ids] for a in range(7)}
        obs_evidence={a:source.raw_arrays[f'tool_{a}'][ids] if a in (0,1,2,4) else evidence[a] for a in range(7)} if config.get('observation_uncalibrated') else None
        executed=np.zeros((n,7),bool);done=np.zeros(n,bool);accepted=np.zeros(n,bool)
        remaining=np.full(n,budget);cost=np.zeros(n);steps=np.zeros(n);paths=[[] for _ in ids]
        trace=[]
        while not done.all():
            obs,p,count,entropy=observe(evidence,executed,remaining,budget,steps,cost,costs,hide)
            if obs_evidence is not None:obs=observe(obs_evidence,executed,remaining,budget,steps,cost,costs,hide)[0]
            mask=np.ones((n,9),bool)
            for a in range(7):mask[:,a]=~executed[:,a]&(remaining+1e-8>=costs[a])&np.isfinite(evidence[a]).any(1)
            mask[:,4]&=executed[:,3];mask[:,7]=count>0
            for a in disabled:mask[:,a]=False
            if force_classification:mask[:,8]=False
            mask[done]=False;mask[done,8]=True
            if not mask.any(1).all():raise ValueError('Empty action mask under configured forced budget')
            actions,q_values=select(policy,obs,mask,p,count,rng,force_classification)
            active=~done
            if trace_folder is not None:
                quantiles=np.empty((int(active.sum()),9,0),np.float32)
                if isinstance(policy,NeuralPolicy):
                    with torch.inference_mode():quantiles=policy.model(torch.from_numpy(obs[active])).numpy()
                labels=source.arrays['label'][ids[active]];selected=actions[active]
                step_reward=np.array([-reward.cost_lambda*costs[a] if a<7 else reward.terminal(int(pred),int(y),a==7)
                    for a,pred,y in zip(selected,p[active].argmax(1),labels)])
                trace.append({'heartbeat_id':source.ids[ids[active]],'patient_group':source.groups[ids[active]],
                    'source_index':ids[active],'ground_truth':labels,'states':obs[active].copy(),'action_masks':mask[active].copy(),
                    'actions':selected.copy(),'step':steps[active].astype(np.int32).copy(),
                    'q_values':q_values[active] if q_values is not None else np.empty((int(active.sum()),0),np.float32),
                    'quantile_values':quantiles,'rewards':step_reward.astype(np.float32),
                    'tool_costs':np.array([costs[a] if a<7 else 0. for a in selected],np.float32)})
            for i in np.flatnonzero(active):paths[i].append(NAMES[actions[i]])
            steps[active]+=1
            for a in range(7):
                take=active&(actions==a);executed[take,a]=True;cost[take]+=costs[a]
            accepted[active&(actions==7)]=True;done|=actions>=7
            remaining=np.maximum(0,budget-cost)
            if steps.max()>8:raise RuntimeError('Finite MDP step bound exceeded')
        _,p,count,_=observe(evidence,executed,remaining,budget,steps,cost,costs,hide)
        if trace_folder is not None:
            np.savez_compressed(trace_folder/f'batch_{start:07d}.npz',**{k:np.concatenate([v[k] for v in trace]) for k in trace[0]})
        predicted=p.argmax(1);elapsed=(time.perf_counter()-t)*1000/n
        for i,index in enumerate(ids):
            label=source.label(index);prediction=int(predicted[i]) if count[i] else None
            rows.append({'heartbeat_id':str(source.ids[index]),'patient_group':str(source.groups[index]),'label':label,
               'prediction':prediction,'probabilities':p[i].astype(float).tolist() if count[i] else None,'accepted':bool(accepted[i]),
               'cost':float(cost[i]),'tool_calls':int(executed[i].sum()),'episode_length':int(steps[i]),
               'reward':reward.terminal(prediction,label,bool(accepted[i]))-reward.cost_lambda*cost[i],
               'latency_ms':elapsed,'estimated_tool_latency_ms':sum(source.manifest['tool_latency'][str(a)]['p50_ms'] for a in np.flatnonzero(executed[i])) if source.manifest.get('tool_latency') else None,
               'path':paths[i]})
    classes=source.manifest.get('classes',list('NSVF'));result=metrics(rows,classes)
    result['patients']={g:metrics([r for r in rows if r['patient_group']==g],classes) for g in sorted(set(source.groups[indices]))}
    result['latency_scope']='amortized vectorized cached policy evaluation, not single-beat live latency'
    if trace_folder is not None:
        write(trace_folder/'manifest.json',{'status':'Completed','cases':len(indices),'state_dim':82,
            'cache_sha256':source.manifest.get('cache_sha256'),'actions':NAMES,'risk':getattr(policy,'risk',None),'tau':getattr(policy,'tau',None),
            'scope':'all actually visited pre-action states, masks, Q/quantile outputs, step rewards and action costs; IDs and offline expert targets are separate arrays and never policy inputs'})
    return result,rows
