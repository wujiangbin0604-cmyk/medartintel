"""Nested OOF professional tools: no outer/validation/calibration patient fitting."""
import argparse
import time
import warnings
from pathlib import Path
import joblib
import numpy as np
import torch
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..data.tools import signal_features
from .split_v2 import verify,digest
from research_extensions.rhythm_fusion.src.data import load,fit_scaler,transform
from research_extensions.rhythm_fusion.src.models import make_model,forward
from ..analysis.calibration import apply_temperature
from scipy.optimize import minimize_scalar


def ids_for(data,patients):
    return np.flatnonzero(np.isin(data['subject_group'],patients))


def fit_and_predict(data,fit_ids,target_ids,folder,classes,epochs,seed,smoke=False,init_folder=None):
    folder.mkdir(parents=True,exist_ok=True)
    settings={'fit_id_hash':digest(data['sample_id'][fit_ids].tolist()),'target_id_hash':digest(data['sample_id'][target_ids].tolist()),
              'classes':classes,'epochs':epochs,'seed':seed,'smoke':smoke}
    if init_folder is not None:
        settings['initial_neural_hashes']={name:sha256(init_folder/f'{name}.pt') for name in ('A0','A2')}
    if (folder/'completed.json').exists():
        saved=read(folder/'completed.json')
        if saved['settings']!=settings:raise ValueError('Base model protocol changed')
        for name,h in saved['hashes'].items():
            if sha256(folder/name)!=h:raise ValueError('Base model artifact changed')
        with np.load(folder/'predictions.npz',allow_pickle=False) as z:return {k:z[k].copy() for k in z.files},saved
    fit_ids=np.asarray(fit_ids)
    if smoke:
        rng=np.random.default_rng(seed)
        # Explicit smoke-only subsampling per patient/class retains rare-class examples.
        selected=[]
        for g in sorted(set(data['subject_group'][fit_ids])):
            for y in range(len(classes)):
                pool=fit_ids[(data['subject_group'][fit_ids]==g)&(data['label'][fit_ids]==y)]
                selected.extend(rng.choice(pool,min(len(pool),32),replace=False).tolist())
        fit_ids=np.array(selected,dtype=int)
    if set(data['label'][fit_ids])!=set(range(len(classes))):raise ValueError('Base fitting task class unsupported')
    if set(data['subject_group'][fit_ids])&set(data['subject_group'][target_ids]):raise ValueError('Base prediction leakage')
    torch.manual_seed(seed);rng=np.random.default_rng(seed)
    scaler=fit_scaler(data['waveform'][fit_ids],data['rhythm_features'][fit_ids],data['rhythm_valid_mask'][fit_ids],data['sample_id'][fit_ids])
    xf,rf=transform(data['waveform'][fit_ids],data['rhythm_features'][fit_ids],data['rhythm_valid_mask'][fit_ids],scaler)
    xt,rt=transform(data['waveform'][target_ids],data['rhythm_features'][target_ids],data['rhythm_valid_mask'][target_ids],scaler)
    output={};histories={};timings={};started=time.perf_counter()
    counts=np.bincount(data['label'][fit_ids],minlength=len(classes))
    weight=torch.tensor(len(fit_ids)/(len(classes)*counts),dtype=torch.float32)
    for name,action in [('A0',0),('A2',4)]:
        net=make_model(name,len(classes))
        if init_folder is not None:
            initial=torch.load(init_folder/f'{name}.pt',map_location='cpu',weights_only=True)
            if initial['classes']!=classes:raise ValueError('Transfer class space mismatch')
            net.load_state_dict(initial['state_dict'])
        optimizer=torch.optim.Adam(net.parameters(),lr=.001,weight_decay=1e-5)
        criterion=torch.nn.CrossEntropyLoss(weight=weight)
        history=[];x=torch.from_numpy(xf);r=torch.from_numpy(rf);y=torch.from_numpy(data['label'][fit_ids])
        t=time.perf_counter()
        for epoch in range(epochs):
            net.train();total=0.
            for part in np.array_split(rng.permutation(len(y)),max(1,int(np.ceil(len(y)/512)))):
                optimizer.zero_grad(set_to_none=True);loss=criterion(forward(net,name,x[part],r[part]),y[part])
                if not torch.isfinite(loss):raise RuntimeError('Nonfinite base loss')
                loss.backward();optimizer.step();total+=float(loss.detach())*len(part)
            history.append({'epoch':epoch+1,'weighted_training_loss':total/len(y)})
        net.eval();prob=[]
        with torch.inference_mode():
            for start in range(0,len(xt),1024):
                prob.append(forward(net,name,torch.from_numpy(xt[start:start+1024]),torch.from_numpy(rt[start:start+1024])).softmax(1).numpy())
        p=np.concatenate(prob);p=np.pad(p,((0,0),(0,4-len(classes))))
        output[f'tool_{action}']=p.astype(np.float32)
        torch.save({'state_dict':net.state_dict(),'model_id':name,'classes':classes,'scaler':scaler,'seed':seed,'epochs':epochs},folder/f'{name}.pt')
        histories[name]=history;timings[name]=time.perf_counter()-t
        print(folder.name,name,'fit',len(fit_ids),'target',len(target_ids),'seconds',round(timings[name],1),flush=True)
    estimators={'lr':make_pipeline(StandardScaler(),LogisticRegression(max_iter=500,tol=1e-3,class_weight='balanced',random_state=seed)),
                'rf':RandomForestClassifier(n_estimators=10 if smoke else 100,max_depth=18,min_samples_leaf=2,
                     class_weight='balanced_subsample',random_state=seed,n_jobs=2)}
    captured=[]
    for name,action in [('lr',2),('rf',1)]:
        t=time.perf_counter();model=estimators[name]
        with warnings.catch_warnings(record=True) as records:
            warnings.simplefilter('always');model.fit(xf.reshape(len(xf),-1),data['label'][fit_ids])
        captured.extend({'model':name,'warning':str(w.message)} for w in records)
        p=model.predict_proba(xt.reshape(len(xt),-1));p=np.pad(p,((0,0),(0,4-len(classes))))
        output[f'tool_{action}']=p.astype(np.float32);joblib.dump(model,folder/f'{name}.joblib')
        timings[name]=time.perf_counter()-t
    np.savez_compressed(folder/'predictions.npz',**output)
    write(folder/'history.json',histories);write(folder/'scaler.json',scaler)
    provenance={'settings':settings,'fit_patients':sorted(set(data['subject_group'][fit_ids])),
       'prediction_patients':sorted(set(data['subject_group'][target_ids])),
       'actual_fit_samples':len(fit_ids),'fit_class_counts':counts.tolist(),'warnings':captured,
       'seconds':time.perf_counter()-started,'timings':timings,
       'hashes':{p.name:sha256(p) for p in folder.iterdir() if p.is_file() and p.name!='completed.json'}}
    write(folder/'completed.json',provenance)
    return output,provenance


def build(protocol_name,fold,smoke=False):
    torch.set_num_threads(2)
    protocol=read(ARTIFACTS/'patient_splits'/f'{protocol_name}_nested_v2.json');verify(protocol)
    classes=protocol['classes'];raw=load()
    keep=raw['label']<len(classes)
    data={k:v[keep] for k,v in raw.items()};p=protocol['folds'][fold]['partitions']
    root=ARTIFACTS/('nested_smoke_v2' if smoke else 'nested_v2')/protocol_name/f'fold{fold}'
    cache=root/'cache';cache.mkdir(parents=True,exist_ok=True)
    if (cache/'manifest.json').exists():
        from ..data.evidence_cache import EvidenceCache
        return EvidenceCache.load(cache)
    arrays={f'tool_{a}':np.full((len(data['label']),4),np.nan,np.float32) for a in (0,1,2,4)}
    lineage=[]
    for inner,cf in enumerate(p['inner_crossfit']):
        fit_ids=ids_for(data,cf['fit_patients']);target_ids=ids_for(data,cf['heldout_patients'])
        result,provenance=fit_and_predict(data,fit_ids,target_ids,root/'base'/f'inner{inner}',classes,1 if smoke else protocol['base_epochs'],20261207+fold*10+inner,smoke)
        for key,v in result.items():arrays[key][target_ids]=v
        lineage.append({'role':'policy_train_oof','inner_fold':inner,'target_ids_hash':digest(data['sample_id'][target_ids].tolist()),**provenance})
    target_patients=p['policy_validation']+p['calibration']+p['outer_evaluation']
    target_ids=ids_for(data,target_patients)
    result,provenance=fit_and_predict(data,ids_for(data,p['base_final_fit']),target_ids,root/'base/final',classes,1 if smoke else protocol['base_epochs'],20261207+fold*10+9,smoke)
    for key,v in result.items():arrays[key][target_ids]=v
    lineage.append({'role':'final_heldout_predictions',**provenance})
    if any(not np.isfinite(v).all() for v in arrays.values()):raise ValueError('Incomplete nested predictions')
    raw_scores={k:v.copy() for k,v in arrays.items()}
    cal=ids_for(data,p['calibration']);y=data['label'][cal];temperatures={}
    for action in (0,1,2,4):
        scores=arrays[f'tool_{action}'][:,:len(classes)]
        def loss(logt):
            pp=apply_temperature(scores[cal],np.exp(logt));return float(-np.log(np.maximum(pp[np.arange(len(y)),y],1e-12)).mean())
        fit=minimize_scalar(loss,bounds=(-3,3),method='bounded')
        temp=float(np.exp(fit.x));temperatures[str(action)]={'temperature':temp,'nll_before':loss(0.),'nll_after':float(fit.fun)}
        pp=apply_temperature(scores,temp);arrays[f'tool_{action}']=np.pad(pp,((0,0),(0,4-len(classes)))).astype(np.float32)
    arrays['tool_3']=np.where(data['rhythm_valid_mask'],data['rhythm_features'],np.nan)
    features=[signal_features(w) for w in data['waveform']]
    arrays['tool_5']=np.stack([v[1] for v in features]);arrays['tool_6']=np.stack([v[0] for v in features])
    arrays.update(patient_group=data['subject_group'],heartbeat_id=data['sample_id'],record_id=data['record_id'],
                  annotation_sample=data['annotation_sample'],label=data['label'])
    np.savez_compressed(cache/'evidence.npz',**arrays)
    np.savez_compressed(cache/'uncalibrated.npz',**raw_scores)
    write(cache/'lineage.json',lineage);write(cache/'calibration.json',{'patients':p['calibration'],'tools':temperatures,'class_support':np.bincount(y,minlength=len(classes)).tolist()})
    models={str(path.relative_to(ROOT).as_posix()):sha256(path) for path in (root/'base').rglob('*') if path.is_file() and path.suffix in ('.pt','.joblib')}
    manifest={'version':2,'samples':len(data['label']),'patient_groups':len(set(data['subject_group'])),'classes':classes,
       'outer_fold':fold,'smoke':smoke,'protocol':{'version':protocol['version'],'partitions':{k:p[k] for k in ('policy_train','policy_validation','calibration','outer_evaluation')}},
       'split_sha256':protocol['split_sha256'],'checkpoint_hashes':models,'local_model_hashes':{'lineage.json':sha256(cache/'lineage.json'),'calibration.json':sha256(cache/'calibration.json')},
       'cache_sha256':sha256(cache/'evidence.npz'),'source_sha256':protocol['source_sha256'],'classification':'calibrated equal mean; OOF model per training patient',
       'lineage_sha256':sha256(cache/'lineage.json')}
    write(cache/'manifest.json',manifest)
    print('Completed cache',protocol_name,fold,'F training',int(np.sum((data['label']==3)&np.isin(data['subject_group'],p['policy_train']))),flush=True)
    from ..data.evidence_cache import EvidenceCache
    return EvidenceCache(arrays,manifest)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--protocol',choices=['nsv','nsvf'],default='nsvf');parser.add_argument('--folds',nargs='+',type=int,default=list(range(5)));parser.add_argument('--smoke',action='store_true');args=parser.parse_args()
    for fold in args.folds:build(args.protocol,fold,args.smoke)
