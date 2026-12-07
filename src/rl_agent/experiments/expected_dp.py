"""Count-estimated abstract-state MDP, distinct from full-information case oracle."""
from collections import Counter,defaultdict
import numpy as np
from ..envs.action_registry import COSTS,PREDICTORS
from ..envs.observation_builder import summary
from .counterfactual import reachable


def key_for(bits,pred,confidence):
    return (int(bits),int(pred) if pred is not None else -1,min(4,int(confidence*5)))


class ExpectedDPModel:
    def __init__(self,values):self.values=values
    def predict(self,x):
        executed=x[:,62:69]>0
        probabilities=np.stack([x[:,0:4],x[:,4:8],x[:,8:12],x[:,19:23]],axis=1)
        active=executed[:,PREDICTORS];n=active.sum(1)
        p=(probabilities*active[:,:,None]).sum(1)/np.maximum(n[:,None],1)
        bits=executed.astype(int)@np.array([1<<a for a in range(7)])
        result=[]
        for i in range(len(x)):
            key=key_for(bits[i],int(p[i].argmax()) if n[i] else None,float(p[i].max()))
            result.append(self.values.get(key,self.values.get((int(bits[i]),'all'),np.full(9,-5.))))
        return np.asarray(result)


def fit_expected(source,indices,budget=.5):
    counts=Counter();correct=Counter();transitions=defaultdict(Counter)
    for index in indices:
        keys={};label=source.label(index)
        for bits in range(128):
            if not reachable(bits) or sum(COSTS[a] for a in range(7) if bits&(1<<a))>budget+1e-8:continue
            e={a:source.execute(index,a) for a in range(7) if bits&(1<<a)};s=summary(e)
            confidence=max(s['probabilities']) if s['probabilities'] is not None else 0.
            keys[bits]=key_for(bits,s['prediction'],confidence)
            for key in (keys[bits],(bits,'all')):
                counts[key]+=1;correct[key]+=int(s['prediction']==label)
        for bits,key in keys.items():
            for a in range(7):
                nxt=bits|(1<<a)
                if nxt==bits or nxt not in keys:continue
                transitions[(key,a)][keys[nxt]]+=1
                transitions[((bits,'all'),a)][keys[nxt]]+=1
    values={};best={}
    for key in sorted(counts,key=lambda k:-k[0]):
        bits=key[0];q=np.full(9,-5.);q[8]=-.3
        if any(bits&(1<<a) for a in PREDICTORS):q[7]=3*correct[key]/counts[key]-2
        for a in range(7):
            counter=transitions.get((key,a))
            if counter:q[a]=-COSTS[a]+sum(n*best[k] for k,n in counter.items())/sum(counter.values())
        values[key]=q;best[key]=float(q.max())
    return ExpectedDPModel(values)
