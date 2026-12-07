"""Dense supervised/entropy baselines using every legal policy-training heartbeat."""
from collections import Counter,defaultdict
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from ..common import write,read,sha256
from ..data.patient_split import indices_for
from ..envs.action_registry import COSTS,PREDICTORS
from ..policies.supervised import FittedPolicy
from .counterfactual import reachable
from .batch_evaluation import observe
from .expected_dp import ExpectedDPModel


def vector_oracle(source,ids,budget=.5):
    labels=source.arrays['label'][ids];values={};actions={}
    available=np.stack([np.isfinite(source.arrays[f'tool_{a}'][ids]).any(1) for a in range(7)],1)
    for bits in range(127,-1,-1):
        if not reachable(bits) or sum(COSTS[a] for a in range(7) if bits&(1<<a))>budget+1e-8:continue
        q=np.full((len(ids),9),-np.inf);q[:,8]=-.3;active=[a for a in PREDICTORS if bits&(1<<a)]
        if active:
            p=np.mean([source.arrays[f'tool_{a}'][ids] for a in active],0);q[:,7]=np.where(p.argmax(1)==labels,1.,-2.)
        for a in range(7):
            nxt=bits|(1<<a)
            if nxt!=bits and nxt in values:q[:,a]=np.where(available[:,a],-COSTS[a]+values[nxt],-np.inf)
        actions[bits]=q;values[bits]=q.max(1)
    return actions


def joint_weights(source,ids):
    labels=source.arrays['label'][ids];groups=source.groups[ids];weights=np.zeros(len(ids));classes=sorted(set(labels))
    for k in classes:
        patients=sorted(set(groups[labels==k]))
        for patient in patients:
            mask=(labels==k)&(groups==patient);weights[mask]=1/(len(classes)*len(patients)*mask.sum())
    return weights*len(ids)


def training_data(source,ids,seed=42):
    rng=np.random.default_rng(seed);xs=[];qs=[];gains=[];ws=[];weights=joint_weights(source,ids)
    for start in range(0,len(ids),2048):
        batch=ids[start:start+2048];n=len(batch);table=vector_oracle(source,batch);subsets=np.array(sorted(table));bits_available=((subsets[:,None]>>np.arange(7))&1).astype(bool)
        available=np.stack([np.isfinite(source.arrays[f'tool_{a}'][batch]).any(1) for a in range(7)],1)
        valid=(~bits_available[None,:,:]|available[:,None,:]).all(2);random=rng.random((n,len(subsets)-1));random[~valid[:,1:]]=np.inf
        chosen=np.c_[np.zeros(n,int),subsets[1:][np.argpartition(random,2,axis=1)[:,:3]]]
        case=np.repeat(np.arange(n),4);bits=chosen.reshape(-1);executed=((bits[:,None]>>np.arange(7))&1).astype(bool)
        evidence={a:source.arrays[f'tool_{a}'][batch[case]] for a in range(7)};cost=executed@np.array(COSTS[:7])
        x,p,count,entropy=observe(evidence,executed,.5-cost,.5,executed.sum(1),cost,COSTS)
        target=np.empty((len(case),9));gain=np.full_like(target,-5.)
        for subset in np.unique(bits):
            rows=bits==subset;target[rows]=table[int(subset)][case[rows]]
        for a in range(7):
            legal=~executed[:,a] & available[case,a] & (.5-cost+1e-8>=COSTS[a])
            if a==4:legal&=executed[:,3]
            before=np.where(count>0,entropy,np.log(len(source.manifest['classes'])))
            if a in PREDICTORS:
                after=(p*count[:,None]+evidence[a])/(count+1)[:,None];after_entropy=-np.sum(after*np.log(np.maximum(after,1e-12)),1)
            else:after_entropy=before
            gain[legal,a]=(before[legal]-after_entropy[legal])/COSTS[a]
        xs.append(x);qs.append(np.where(np.isfinite(target),target,-5.));gains.append(gain);ws.append(np.repeat(weights[start:start+2048],4))
    return np.concatenate(xs),np.concatenate(qs),np.concatenate(gains),np.concatenate(ws)


def fit_expected_full(source,ids):
    # Each abstract state is (acquired subset, current argmax, confidence quintile).
    weights=joint_weights(source,ids);keys={};correct={};counts={};transitions=defaultdict(dict);valids={}
    availability=np.stack([np.isfinite(source.arrays[f'tool_{a}'][ids]).any(1) for a in range(7)],1)
    labels=source.arrays['label'][ids];size=3200
    def decode(code):
        bits,offset=divmod(int(code),25);pred,bin=divmod(offset,5);return bits,pred-1,bin
    for bits in range(128):
        if not reachable(bits):continue
        active=[a for a in PREDICTORS if bits&(1<<a)];subset=[a for a in range(7) if bits&(1<<a)]
        valid=availability[:,subset].all(1) if subset else np.ones(len(ids),bool);valids[bits]=valid
        p=np.mean([source.arrays[f'tool_{a}'][ids] for a in active],0) if active else np.zeros((len(ids),4))
        pred=p.argmax(1) if active else np.full(len(ids),-1);bins=np.minimum(4,(p.max(1)*5).astype(int));code=bits*25+(pred+1)*5+bins;keys[bits]=code
        c=np.bincount(code[valid],weights=weights[valid],minlength=size);r=np.bincount(code[valid],weights=weights[valid]*(pred[valid]==labels[valid]),minlength=size)
        for value in np.flatnonzero(c):counts[decode(value)]=float(c[value]);correct[decode(value)]=float(r[value])
        counts[(bits,'all')]=float(weights[valid].sum());correct[(bits,'all')]=float(np.sum(weights[valid]*(pred[valid]==labels[valid])))
    for bits,codes in keys.items():
        for action in range(7):
            nxt=bits|(1<<action)
            if nxt==bits or nxt not in keys:continue
            valid=valids[bits]&valids[nxt];pair=codes[valid]*size+keys[nxt][valid]
            unique,inverse=np.unique(pair,return_inverse=True);mass=np.bincount(inverse,weights=weights[valid])
            for value,n in zip(unique,mass):
                current,next=divmod(int(value),size);key,target=decode(current),decode(next)
                transitions[(key,action)][target]=float(n)
                fallback=transitions[((bits,'all'),action)];fallback[target]=fallback.get(target,0.)+float(n)
    best={};values={}
    for key in sorted(counts,key=lambda k:-k[0]):
        bits=key[0];q=np.full(9,-5.);q[8]=-.3
        if any(bits&(1<<a) for a in PREDICTORS):q[7]=3*correct[key]/max(1e-15,counts[key])-2
        for action in range(7):
            counter=transitions.get((key,action))
            if counter:q[action]=-COSTS[action]+sum(mass*best[target] for target,mass in counter.items())/sum(counter.values())
        values[key]=q;best[key]=float(q.max())
    return ExpectedDPModel(values)


def fit_full(source,folder):
    folder=folder/'full_training_v2';folder.mkdir(parents=True,exist_ok=True);manifest=folder/'manifest.json';ids=indices_for(source,'policy_train')
    if not manifest.exists():
        x,q,gains,weights=training_data(source,ids)
        for name,y in [('supervised',q),('greedy',gains)]:
            model=ExtraTreesRegressor(n_estimators=64,max_depth=14,min_samples_leaf=5,n_jobs=2,random_state=42)
            model.fit(x,y,sample_weight=weights);joblib.dump(model,folder/f'{name}.joblib')
        joblib.dump(fit_expected_full(source,ids),folder/'expected_dp.joblib')
        write(manifest,{'status':'Completed','version':'full-patient-class-weighted-v2.1','training_cases':len(ids),'training_states':len(x),
            'state_sampling':'initial state plus three uniformly sampled legal distinct subsets per heartbeat, fixed seed42',
            'fitting_patients':source.manifest['protocol']['partitions']['policy_train'],'weighting':'same class then patient then beat prior as primary RL episode sampler',
            'cache_sha256':source.manifest['cache_sha256'],'split_sha256':source.manifest['split_sha256'],
            'hashes':{name:sha256(folder/name) for name in ('supervised.joblib','greedy.joblib','expected_dp.joblib')},
            'scope':'all legal policy-training labels; full-information continuation is a training target only, never accessed at inference'})
    saved=read(manifest)
    if saved['cache_sha256']!=source.manifest['cache_sha256']:raise ValueError('Full baseline cache mismatch')
    for name,h in saved['hashes'].items():
        if sha256(folder/name)!=h:raise ValueError('Full baseline artifact changed')
    return FittedPolicy(joblib.load(folder/'greedy.joblib'),True),FittedPolicy(joblib.load(folder/'supervised.joblib')),FittedPolicy(joblib.load(folder/'expected_dp.joblib'))
