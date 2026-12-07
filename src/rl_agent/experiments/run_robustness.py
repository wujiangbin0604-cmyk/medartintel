"""Actual target-domain perturbations, recomputed model outputs and legal rollouts."""
import argparse
import numpy as np
import torch
from ..common import ARTIFACTS,read,write,sha256
from ..data.evidence_cache import EvidenceCache
from ..data.tools import signal_features
from ..policies.baselines import FixedPolicy,RulePolicy
from ..policies.dqn import NeuralPolicy
from ..envs.action_registry import COSTS
from .external_protocol import build as protocol_for
from .run_external_transfer import load_data,frozen_predict,source_checkpoint
from .batch_evaluation import evaluate_batch
from .evaluate_nested import save_predictions


SCENARIOS={'clean':[0.],'gaussian':[.01,.05,.1],'baseline_wander':[.05,.1,.2],
    'powerline':[.01,.05,.1],'local_missing':[.05,.1,.2],'amplitude':[.5,.75,1.25,1.5],
    'rr_missing':[.25,.5,1.]}


def perturb(data,kind,strength,seed=20261207):
    result={k:v.copy() for k,v in data.items()};rng=np.random.default_rng(seed);wave=result['waveform'];n=len(wave)
    time=np.arange(253)/360.
    if kind=='gaussian':wave+=rng.normal(0,strength,wave.shape).astype(np.float32)
    elif kind in ('baseline_wander','powerline'):
        frequency=.33 if kind=='baseline_wander' else 50.
        phase=rng.uniform(0,2*np.pi,(n,1,1));wave+=np.asarray(strength*np.sin(2*np.pi*frequency*time[None,None,:]+phase),np.float32)
    elif kind=='local_missing':
        width=max(1,int(round(253*strength)));starts=rng.integers(0,254-width,n)
        for i,start in enumerate(starts):wave[i,:,start:start+width]=0.
    elif kind=='amplitude':wave*=strength
    elif kind=='rr_missing':
        missing=rng.random(result['rhythm_valid_mask'].shape)<strength
        result['rhythm_valid_mask'][missing]=0;result['rhythm_features'][missing]=np.nan
    elif kind!='clean':raise ValueError('Unknown perturbation')
    return result


def methods(protocol):
    selected=[('CNN',FixedPolicy((0,))),('Fusion',FixedPolicy((3,4))),('Rule',RulePolicy())]
    for algorithm in ('dqn','double_dqn','qr_dqn'):
        path=ARTIFACTS/'nested_v2'/protocol/'fold0/runs'/f'{algorithm}_seed42/best.pt'
        result=read(path.parent/'result.json')
        if result['status']!='Completed' or sha256(path)!=result['checkpoint_sha256']:raise RuntimeError('Source policy not frozen')
        selected.append((algorithm,NeuralPolicy.load(path)))
    risk=NeuralPolicy.load(path);risk.risk='cvar';risk.tau=.2;selected.append(('CVaR',risk))
    return selected


def run(protocol):
    torch.set_num_threads(2);locked=protocol_for();data=load_data(protocol)
    keep=np.isin(data['subject_group'],locked['partitions']['outer_evaluation']);data={k:v[keep] for k,v in data.items()}
    policies=methods(protocol);summaries=[];root=ARTIFACTS/'robustness_v2'/protocol
    for kind,strengths in SCENARIOS.items():
        for strength in strengths:
            folder=root/f'{kind}_{strength}';done=folder/'summary.json'
            if done.exists():summaries.extend(read(done)['rows']);continue
            changed=perturb(data,kind,strength);ids=np.arange(len(changed['label']));scores=frozen_predict(changed,ids,protocol)
            features=[signal_features(w) for w in changed['waveform']]
            arrays={**scores,'tool_3':np.where(changed['rhythm_valid_mask'],changed['rhythm_features'],np.nan),
                'tool_5':np.stack([v[1] for v in features]),'tool_6':np.stack([v[0] for v in features]),
                'patient_group':changed['subject_group'],'heartbeat_id':changed['sample_id'],'label':changed['label']}
            folder.mkdir(parents=True,exist_ok=True);np.savez_compressed(folder/'evidence.npz',**arrays)
            source=EvidenceCache(arrays,{'classes':list('NSV' if protocol=='nsv' else 'NSVF'),'cache_sha256':sha256(folder/'evidence.npz')})
            rows=[]
            for name,policy in policies:
                m,predictions=evaluate_batch(policy,source,ids);forced,_=evaluate_batch(policy,source,ids,force_classification=True)
                save_predictions(folder/(name+'_predictions.json'),predictions)
                row={'protocol':protocol,'perturbation':kind,'strength':strength,'method':name,
                    'samples':len(ids),'patients':len(set(source.groups)),'F_support':int(np.sum(source.arrays['label']==3)),
                    'macro_f1':m['macro_f1'],'forced_macro_f1':forced['macro_f1'],'coverage':m['coverage'],
                    'selective_risk':m['selective_risk'],'average_cost':m['average_cost'],'average_tool_calls':m['average_tool_calls'],
                    'mean_reward':m['average_reward'],'tool_transitions':transition(predictions)}
                rows.append(row)
            write(done,{'status':'Completed','rows':rows,'seed':20261207,'source_sha256':locked['source_sha256'],
                'scope':'all untouched INCART outer patients; perturb prefiltered input windows, then recompute all waveform features and model outputs; source calibration frozen'})
            summaries.extend(rows);print(protocol,kind,strength,'Completed',len(ids),flush=True)
    write(root/'summary.json',{'status':'Completed','rows':summaries,'parameters':SCENARIOS})


def transition(rows):
    from ..envs.action_registry import NAMES
    matrix=np.zeros((9,9),int)
    for row in rows:
        for a,b in zip(row['path'],row['path'][1:]):matrix[NAMES.index(a),NAMES.index(b)]+=1
    return matrix.tolist()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--protocol',choices=['nsv','nsvf'],default='nsvf');a=p.parse_args();run(a.protocol)
