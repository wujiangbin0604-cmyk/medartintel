"""Real INCART transfer: independent base/policy adaptation and untouched patients."""
import argparse
import gc
import numpy as np
import torch
from scipy.optimize import minimize_scalar
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..data.evidence_cache import EvidenceCache
from ..data.nested_tools import NestedTools
from ..data.tools import signal_features
from ..data.patient_split import indices_for
from ..analysis.calibration import apply_temperature
from ..training.train import train
from ..policies.dqn import NeuralPolicy
from research_extensions.rhythm_fusion.src.data import transform
from research_extensions.rhythm_fusion.src.models import forward
from .build_nested_cache import fit_and_predict,ids_for
from .external_protocol import build as protocol_for
from .run_nested_cv import task,config
from .evaluate_nested import evaluate_method


def load_data(protocol):
    path=ROOT/'data/external/incart_processed/development.npz'
    if sha256(path)!=protocol_for()['source_sha256']:raise ValueError('External input changed')
    with np.load(path,allow_pickle=False) as z:
        keep=z['label']<(3 if protocol=='nsv' else 4)
        return {k:z[k][keep] for k in z.files}


def sample_labels(data,pool,cap,seed=42):
    selected=[];rng=np.random.default_rng(seed)
    for k in range(int(data['label'].max())+1):
        ids=pool[data['label'][pool]==k];selected.extend(rng.choice(ids,min(cap,len(ids)),replace=False).tolist())
    return np.array(selected,dtype=int)


def frozen_predict(data,ids,protocol):
    tools=NestedTools(ARTIFACTS/'nested_v2'/protocol/'fold0');output={f'tool_{a}':[] for a in (0,1,2,4)}
    for start in range(0,len(ids),2048):
        part=ids[start:start+2048];x,r=transform(data['waveform'][part],data['rhythm_features'][part],data['rhythm_valid_mask'][part],tools.scaler)
        for action in (0,1,2,4):
            if action in (0,4):
                net,name=tools.neural[action]
                with torch.inference_mode():p=forward(net,name,torch.from_numpy(x),torch.from_numpy(r)).softmax(1).numpy()
            else:p=(tools.rf if action==1 else tools.lr).predict_proba(x.reshape(len(x),-1))
            p=apply_temperature(p,tools.temperatures[str(action)]['temperature'])
            output[f'tool_{action}'].append(np.pad(p,((0,0),(0,4-len(tools.classes)))).astype(np.float32))
    return {k:np.concatenate(v) for k,v in output.items()}


def build_cache(protocol,mode,cap=200):
    torch.set_num_threads(2);locked=protocol_for();parts=locked['partitions'];classes=list('NSV' if protocol=='nsv' else 'NSVF')
    root=ARTIFACTS/'external_v2'/protocol/(mode if mode=='frozen' else f'{mode}_labels{cap}');cache=root/'cache'
    if (cache/'manifest.json').exists():return EvidenceCache.load(cache)
    data=load_data(protocol);target_groups=sum([parts[key] for key in ('policy_train','policy_validation','calibration','outer_evaluation')],[])
    target=ids_for(data,target_groups);fit=sample_labels(data,ids_for(data,parts['base_adaptation']),cap)
    if mode=='frozen':
        scores=frozen_predict(data,target,protocol)
        hashes=read(ARTIFACTS/'nested_v2'/protocol/'fold0/cache/manifest.json')['checkpoint_hashes'];calibration={'scope':'source calibration frozen'}
    else:
        scores,provenance=fit_and_predict(data,fit,target,root/'base/final',classes,12,20261207,
            init_folder=ARTIFACTS/'nested_v2'/protocol/'fold0/base/final' if mode=='adapted' else None)
        hashes={str((root/'base/final'/name).relative_to(ROOT).as_posix()):value for name,value in provenance['hashes'].items() if name.endswith(('.pt','.joblib'))}
        cal=np.isin(data['subject_group'][target],parts['calibration']);y=data['label'][target][cal];temperatures={}
        for key,score in scores.items():
            def loss(t):
                p=apply_temperature(score[cal,:len(classes)],np.exp(t));return float(-np.log(np.maximum(p[np.arange(len(y)),y],1e-12)).mean())
            result=minimize_scalar(loss,bounds=(-3,3),method='bounded');temperatures[key]={'temperature':float(np.exp(result.x)),'nll':float(result.fun)}
            scores[key]=np.pad(apply_temperature(score[:,:len(classes)],np.exp(result.x)),((0,0),(0,4-len(classes)))).astype(np.float32)
        calibration={'patients':parts['calibration'],'tools':temperatures,'scope':'target calibration patients only'}
    subset={k:v[target] for k,v in data.items()};features=[signal_features(w) for w in subset['waveform']]
    arrays={**scores,'tool_3':np.where(subset['rhythm_valid_mask'],subset['rhythm_features'],np.nan),
        'tool_5':np.stack([v[1] for v in features]),'tool_6':np.stack([v[0] for v in features]),
        'patient_group':subset['subject_group'],'heartbeat_id':subset['sample_id'],'record_id':subset['record_id'],
        'annotation_sample':subset['annotation_sample'],'label':subset['label']}
    cache.mkdir(parents=True,exist_ok=True);np.savez_compressed(cache/'evidence.npz',**arrays);write(cache/'calibration.json',calibration)
    manifest={'version':2,'dataset':'INCART','classes':classes,'samples':len(target),'base_mode':mode,
        'source_sha256':locked['source_sha256'],'split_sha256':locked['split_sha256'],'checkpoint_hashes':hashes,
        'cache_sha256':sha256(cache/'evidence.npz'),'protocol':{'version':locked['version'],'partitions':{k:parts[k] for k in ('policy_train','policy_validation','calibration','outer_evaluation')}},
        'actual_base_label_counts':np.bincount(data['label'][fit],minlength=len(classes)).tolist() if mode!='frozen' else [0]*len(classes),
        'actual_base_fit_patients':sorted(set(data['subject_group'][fit])) if mode!='frozen' else [],
        'label_budget_per_class':cap if mode!='frozen' else 0,'calibration':calibration}
    write(cache/'manifest.json',manifest);del data,subset;gc.collect()
    return EvidenceCache.load(cache)


def source_checkpoint(protocol):
    path=ARTIFACTS/'nested_v2'/protocol/'fold0/runs/dqn_seed42/best.pt'
    result=read(path.parent/'result.json')
    if result['status']!='Completed' or sha256(path)!=result['checkpoint_sha256']:raise RuntimeError('Source policy is not frozen')
    return path


def cache_task(protocol,mode,cap=200):
    def work():
        source=build_cache(protocol,mode,cap)
        return {'cache_sha256':source.manifest['cache_sha256'],'samples':len(source),
            'actual_base_label_counts':source.manifest['actual_base_label_counts']}
    return task(f'external_cache_{protocol}_{mode}_labels{cap if mode!="frozen" else 0}',
        {'stage':'external_cache','protocol':protocol,'dataset':'INCART','base_mode':mode,'label_budget':cap},work)


def train_target(protocol,group,cap,steps):
    mode={'T03':'frozen','T04':'adapted','T05':'scratch'}[group];source=build_cache(protocol,mode,cap)
    data={'label':source.arrays['label']};fit=sample_labels(data,indices_for(source,'policy_train'),cap)
    folder=ARTIFACTS/'external_v2'/protocol/'policies'/f'{group}_labels{cap}_steps{steps}_seed42'
    cfg={**config(),'training_ids':fit.tolist(),'validation_interval':min(5000,steps)}
    if group in ('T03','T04'):
        checkpoint=source_checkpoint(protocol);cfg.update(initial_checkpoint=str(checkpoint.relative_to(ROOT).as_posix()),initial_checkpoint_sha256=sha256(checkpoint))
    def work():
        result=read(folder/'result.json') if (folder/'result.json').exists() else train(source,folder,'dqn',steps,42,config=cfg,resume=(folder/'resume.pt').exists())
        return {**result,'policy_label_counts':np.bincount(source.arrays['label'][fit],minlength=len(source.manifest['classes'])).tolist(),
            'adaptation_patients':sorted(set(source.groups[fit])),'path':str(folder.relative_to(ROOT))}
    task(f'external_{protocol}_{group}_labels{cap}_steps{steps}',{'stage':'external_adaptation','protocol':protocol,
        'group':group,'seed':42,'steps':steps,'dataset':'INCART','cache_sha256':source.manifest['cache_sha256'],
        'split_sha256':source.manifest['split_sha256'],'config':cfg,'result_path':str(folder.relative_to(ROOT))},work)
    return folder


def evaluate(protocol):
    # Freeze the complete predeclared target experiment set before inspecting target outer performance.
    locked=protocol_for()
    for group in ('T03','T04','T05'):
        for cap in locked['label_budgets_per_class']:
            for steps in locked['interaction_budgets']:
                path=ARTIFACTS/'external_v2'/protocol/'policies'/f'{group}_labels{cap}_steps{steps}_seed42/result.json'
                if not path.exists() or read(path)['status']!='Completed':raise RuntimeError('Freeze all target policies first')
    records=[]
    for group,(base,policy_mode) in locked['groups'].items():
        caps=[0] if group=='T01' else locked['label_budgets_per_class']
        for cap in caps:
            source=build_cache(protocol,base,cap or 200)
            for steps in ([0] if policy_mode=='frozen' else locked['interaction_budgets']):
                checkpoint=source_checkpoint(protocol) if policy_mode=='frozen' else ARTIFACTS/'external_v2'/protocol/'policies'/f'{group}_labels{cap}_steps{steps}_seed42/best.pt'
                folder=ARTIFACTS/'external_v2'/protocol/'evaluation'/f'{group}_labels{cap}_steps{steps}'
                m=evaluate_method(source,NeuralPolicy.load(checkpoint),folder,protocol,0,group,42)
                records.append({k:v for k,v in m.items() if not isinstance(v,(dict,list))}|{'labels_per_class_cap':cap,'interaction_steps':steps,
                    'base_mode':base,'policy_mode':policy_mode,'checkpoint_sha256':sha256(checkpoint),'actual_base_label_counts':source.manifest['actual_base_label_counts']})
    write(ARTIFACTS/'external_v2'/protocol/'summary.json',{'status':'Completed','protocol':protocol,'rows':records,'target_protocol':locked})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--protocol',choices=['nsv','nsvf'],default='nsvf');p.add_argument('--stage',choices=['cache','train','evaluate','all'],default='cache');a=p.parse_args()
    locked=protocol_for()
    if a.stage in ('cache','all'):
        cache_task(a.protocol,'frozen')
        for mode in ('adapted','scratch'):
            for cap in locked['label_budgets_per_class']:cache_task(a.protocol,mode,cap)
    if a.stage in ('train','all'):
        for group in ('T03','T04','T05'):
            for cap in locked['label_budgets_per_class']:
                for steps in locked['interaction_budgets']:train_target(a.protocol,group,cap,steps)
    if a.stage in ('evaluate','all'):evaluate(a.protocol)
