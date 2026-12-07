"""Reachable states, patient-independent probes and controlled functional interventions."""
import argparse
import gzip
import json
from itertools import combinations
import joblib
import numpy as np
import pandas as pd
import torch
from scipy.special import softmax
from scipy.stats import rankdata
from scipy.linalg import orthogonal_procrustes
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression,Ridge
from sklearn.metrics import accuracy_score,f1_score,roc_auc_score,average_precision_score,r2_score,mean_absolute_error
from sklearn.decomposition import PCA
from sklearn.cluster import KMeans
from threadpoolctl import threadpool_limits
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..data.patient_split import indices_for
from ..envs.action_registry import COSTS,PREDICTORS,NAMES
from ..envs.observation_builder import observation,summary
from ..envs.ecg_analysis_env import CachedECGAnalysisEnv
from ..policies.dqn import NeuralPolicy,QNetwork
from .run_nested_cv import source_for,SEEDS,ALGORITHMS
from .counterfactual import reachable
from .batch_evaluation import evaluate_batch
from .aggregate_results import paired_stats,holm
from .evaluate_nested import read_predictions

CONCEPTS=['current_error','RR_utility','additional_model_utility','evidence_sufficiency','model_conflict','continuation_advantage']
SEQUENCES=[((),.5),((0,),.5),((0,1),.5),((0,3),.5),((3,4),.5),((0,1,2,3),.2),((0,2,3,4),.3)]


def require_final_main():
    path=ARTIFACTS/'formal_summary/independent_verification.json'
    if not path.exists() or read(path)['status']!='Completed':raise RuntimeError('Complete and independently verify main performance before policy-knowledge analysis')


def oracle_table(source,indices,budget):
    n=len(indices);labels=source.arrays['label'][indices];values={};actions={}
    available=np.stack([np.isfinite(source.arrays[f'tool_{a}'][indices]).any(1) for a in range(7)],1)
    for bits in range(127,-1,-1):
        if not reachable(bits) or sum(COSTS[a] for a in range(7) if bits&(1<<a))>budget+1e-8:continue
        q=np.full((n,9),-np.inf);q[:,8]=-.3
        predictors=[a for a in PREDICTORS if bits&(1<<a)]
        if predictors:
            p=np.mean([source.arrays[f'tool_{a}'][indices] for a in predictors],0);q[:,7]=np.where(p.argmax(1)==labels,1.,-2.)
        for a in range(7):
            nxt=bits|(1<<a)
            if nxt!=bits and nxt in values:q[:,a]=np.where(available[:,a],-COSTS[a]+values[nxt],-np.inf)
        actions[bits]=q;values[bits]=q.max(1)
    return actions


def states(source,folder):
    path=folder/'states.npz'
    if path.exists():
        with np.load(path,allow_pickle=False) as z:return {k:z[k].copy() for k in z.files}
    rng=np.random.default_rng(20261207);selected=[];role=[]
    for name,code in [('policy_train',0),('outer_evaluation',1),('policy_validation',2)]:
        if name not in source.manifest['protocol']['partitions']:continue
        pool=indices_for(source,name)
        for k in range(len(source.manifest['classes'])):
            ids=pool[source.arrays['label'][pool]==k];part=rng.choice(ids,min(80,len(ids)),replace=False)
            selected.extend(part.tolist());role.extend([code]*len(part))
    selected=np.array(selected);tables={budget:oracle_table(source,selected,budget) for budget in sorted({v for _,v in SEQUENCES})}
    values=[];masks=[];targets=[];case_indices=[];roles=[];sequence_names=[];q_targets=[]
    for j,index in enumerate(selected):
        label=source.label(index)
        for sequence,budget in SEQUENCES:
            env=CachedECGAnalysisEnv(source,[index],training=False,budget=budget);obs,info=env.reset(options={'index':int(index)})
            valid=True
            for a in sequence:
                if not env.action_masks()[a]:valid=False;break
                obs,_,_,_,info=env.step(a)
            if not valid:continue
            e=env.evidence;s=summary(e);prediction=s['prediction'];current=int(prediction==label) if prediction is not None else 0
            rr_utility=0.
            if 4 not in e and 3 not in env.disabled and source.available(index,3) and source.available(index,4):
                extra=sum(COSTS[a] for a in (3,4) if a not in e)
                if extra<=env.remaining+1e-8:rr_utility=float(summary({**e,3:source.execute(index,3),4:source.execute(index,4)})['prediction']==label and not current)
            gain=0.
            for a in (0,1,2):
                if env.action_masks()[a]:gain=max(gain,float(summary({**e,a:source.execute(index,a)})['prediction']==label and not current))
            observed=[int(np.argmax(e[a])) for a in PREDICTORS if a in e];conflict=float(len(set(observed))>1)
            bits=sum(1<<a for a in e);q=tables[budget][bits][j];continuation=q[:7].max()
            advantage=float(continuation-q[7:].max()) if np.isfinite(continuation) else 0.
            values.append(obs);masks.append(env.action_masks());case_indices.append(index);roles.append(role[j]);sequence_names.append(','.join(map(str,sequence))+f'@{budget}')
            targets.append([float(prediction!=label) if prediction is not None else np.nan,rr_utility,gain,
                float(prediction is not None and max(s['probabilities'])>=.85 and not conflict),conflict,advantage])
            q_targets.append(np.where(np.isfinite(q),q,-5.))
    data={'X':np.array(values,np.float32),'mask':np.array(masks,bool),'targets':np.array(targets,np.float32),
        'index':np.array(case_indices),'role':np.array(roles),'sequence':np.array(sequence_names),'q_targets':np.array(q_targets,np.float32)}
    data.update(patient=source.groups[data['index']],heartbeat_id=source.ids[data['index']],label=source.arrays['label'][data['index']])
    folder.mkdir(parents=True,exist_ok=True);np.savez_compressed(path,**data)
    write(folder/'state_protocol.json',{'status':'Completed','cache_sha256':source.manifest['cache_sha256'],'cases':len(selected),'states':len(data['X']),
        'training_patients':sorted(set(data['patient'][data['role']==0])),'evaluation_patients':sorted(set(data['patient'][data['role']==1])),
        'development_validation_patients':sorted(set(data['patient'][data['role']==2])),
        'sampling':'at most 80 unique cases per class per role, fixed seed; descriptive balanced analysis cohort, not prevalence performance',
        'concepts':{'current_error':'current acquired-model argmax differs from expert class; undefined without a prediction',
            'RR_utility':'legal addition of RR and Fusion changes incorrect/missing acquired decision to correct',
            'additional_model_utility':'at least one legal unacquired LR/RF/CNN changes incorrect/missing decision to correct',
            'evidence_sufficiency':'acquired max probability >=.85 with no observed model argmax conflict',
            'model_conflict':'at least two observed model argmax labels differ',
            'continuation_advantage':'complete-information best legal continuation return minus best current terminal return, evaluation target only'},
        'nonleakage':'future tool outcomes and expert labels define offline probe targets only; policy X contains acquired evidence and public resource state'})
    return data


def extract(policy,x):
    result={k:[] for k in ('h1','h2','q','distribution')}
    with torch.inference_mode():
        for start in range(0,len(x),512):
            tensor=torch.from_numpy(x[start:start+512]);h1=policy.model.features[:2](tensor);h2=policy.model.features[2:](h1);z=policy.model(tensor)
            for key,value in [('h1',h1),('h2',h2),('q',z.mean(-1)),('distribution',z.flatten(1))]:result[key].append(value.numpy())
    return {k:np.concatenate(v) for k,v in result.items()}


def policies(protocol,fold,folder,data):
    selected=[];seeds=SEEDS if fold==0 else [42]
    for algorithm in ALGORITHMS:
        for seed in seeds:
            path=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/f'{algorithm}_seed{seed}/best.pt'
            assert sha256(path)==read(path.parent/'result.json')['checkpoint_sha256']
            selected.append((f'{algorithm}_seed{seed}',NeuralPolicy.load(path)))
    torch.manual_seed(42);selected.append(('random_seed42',NeuralPolicy(QNetwork())))
    early=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs/double_dqn_seed42/step_5000.pt'
    selected.append(('early_double_dqn_seed42',NeuralPolicy.load(early)))
    path=folder/'supervised_Q.pt'
    if not path.exists():
        torch.manual_seed(42);net=QNetwork();optimizer=torch.optim.Adam(net.parameters(),lr=.0005)
        ids=np.flatnonzero(data['role']==0);rng=np.random.default_rng(42)
        for epoch in range(80):
            for part in np.array_split(rng.permutation(ids),max(1,int(np.ceil(len(ids)/128)))):
                loss=torch.nn.functional.mse_loss(net(torch.from_numpy(data['X'][part]))[:,:,0],torch.from_numpy(data['q_targets'][part]))
                optimizer.zero_grad();loss.backward();optimizer.step()
        torch.save({'state_dict':net.state_dict(),'network':{'quantiles':1,'dueling':False},'risk':'mean','tau':1.,
            'scope':'supervised complete-continuation targets, policy training patients only, fixed 80 epochs'},path)
    selected.append(('supervised_Q',NeuralPolicy.load(path)))
    return selected


def probe(features,data,concept):
    y=data['targets'][:,concept];fit=(data['role']==0)&np.isfinite(y);test=(data['role']==1)&np.isfinite(y)
    result={'n_train':int(fit.sum()),'n_test':int(test.sum()),'train_patients':len(set(data['patient'][fit])),'test_patients':len(set(data['patient'][test]))}
    if concept<5:
        result.update(train_positive=int(y[fit].sum()),test_positive=int(y[test].sum()))
        if len(set(y[fit]))<2 or not test.any():return {**result,'status':'UnsupportedTrainingContrast'},None
        model=make_pipeline(StandardScaler(),LogisticRegression(solver='liblinear',class_weight='balanced',C=1.,max_iter=1000,random_state=42))
        model.fit(features[fit],y[fit]);pred=model.predict(features[test]);score=model.predict_proba(features[test])[:,1]
        supported=len(set(y[test]))==2
        result.update(status='Completed' if supported else 'UnsupportedTestContrast',accuracy=float(accuracy_score(y[test],pred)),macro_f1=float(f1_score(y[test],pred,labels=[0,1],average='macro',zero_division=0)),
            auroc=float(roc_auc_score(y[test],score)) if supported else None,auprc=float(average_precision_score(y[test],score)) if supported else None)
        validation=(data['role']==2)&np.isfinite(y)
        if len(set(y[validation]))==2:result['validation_auroc']=float(roc_auc_score(y[validation],model.predict_proba(features[validation])[:,1]))
    else:
        model=make_pipeline(StandardScaler(),Ridge(alpha=1.));model.fit(features[fit],y[fit]);pred=model.predict(features[test])
        result.update(status='Completed',r2=float(r2_score(y[test],pred)) if np.var(y[test])>0 else None,mae=float(mean_absolute_error(y[test],pred)))
    return result,model


def representation(protocol,fold):
    source=source_for(protocol,fold);folder=ARTIFACTS/'representation_v2'/protocol/f'fold{fold}';data=states(source,folder)
    selected=policies(protocol,fold,folder,data);records=[];representations={};probe_models={}
    for name,policy in [('raw_observation',None)]+selected:
        values={'raw':data['X']} if policy is None else extract(policy,data['X'])
        if policy is not None:representations[name]=values['h2']
        if policy is not None:np.savez_compressed(folder/(name+'_representations.npz'),**values)
        for layer,features in values.items():
            if layer=='distribution' and not name.startswith('qr_dqn'):continue
            for j,concept in enumerate(CONCEPTS):
                result,model=probe(features,data,j);records.append({'protocol':protocol,'fold':fold,'policy':name,'layer':layer,'concept':concept,**result})
                if model is not None:
                    joblib.dump(model,folder/f'probe_{name}_{layer}_{concept}.joblib')
                    if layer=='h2' and concept=='RR_utility':probe_models[name]=model
        if policy is not None:
            components=PCA(n_components=2,random_state=42).fit(values['h2'][data['role']==0]);projection=components.transform(values['h2'])
            pd.DataFrame({'patient':data['patient'],'label':data['label'],'role':data['role'],'PC1':projection[:,0],'PC2':projection[:,1]}).to_csv(folder/(name+'_PCA.csv'),index=False)
    frame=pd.DataFrame(records);raw={r['concept']:r for r in records if r['policy']=='raw_observation'}
    for row in records:
        reference=raw.get(row['concept'],{})
        if row.get('auroc') is not None and reference.get('auroc') is not None:row['incremental_auroc_over_raw']=row['auroc']-reference['auroc']
        if row.get('validation_auroc') is not None and reference.get('validation_auroc') is not None:row['incremental_validation_auroc_over_raw']=row['validation_auroc']-reference['validation_auroc']
    pd.DataFrame(records).to_csv(folder/'probe_results.csv',index=False)
    write(folder/'probe_results.json',{'status':'Completed','rows':records,'scope':'patient-independent diagnostic probes; not proof of conceptual understanding or clinical causality'})
    similarity=[];transfer=[];test=data['role']==1;fit=data['role']==0
    subset=np.random.default_rng(42).choice(len(data['X']),min(512,len(data['X'])),replace=False)
    gram={};spaces={}
    for name,h in representations.items():
        centered=h[subset]-h[subset].mean(0);g=centered@centered.T;gram[name]=g
        u,s,_=np.linalg.svd(centered,full_matrices=False);count=int(np.searchsorted(np.cumsum(s*s)/max(1e-15,np.sum(s*s)),.99)+1);spaces[name]=u[:,:count]
    for a,b in combinations(representations,2):
        ga,gb=gram[a],gram[b];den=np.linalg.norm(ga)*np.linalg.norm(gb)
        cca=np.linalg.svd(spaces[a].T@spaces[b],compute_uv=False)
        similarity.append({'policy_a':a,'policy_b':b,'cka':float(np.sum(ga*gb)/den) if den>0 else None,'svcca_99pct':float(cca.mean()),'states':len(subset)})
        for first,second in ((a,b),(b,a)):
            if first not in probe_models:continue
            model=probe_models[first];x=representations[first];other=representations[second];y=data['targets'][:,1]
            if len(set(y[test]))<2:
                transfer.append({'probe_from':first,'representation_to':second,'concept':'RR_utility','status':'UnsupportedTestContrast'});continue
            scaler_b=StandardScaler().fit(other[fit]);scaler_a=model.named_steps['standardscaler'];reg=model.named_steps['logisticregression']
            rotation,_=orthogonal_procrustes(scaler_b.transform(other[fit]),scaler_a.transform(x[fit]))
            score=reg.predict_proba(scaler_b.transform(other[test])@rotation)[:,1]
            transfer.append({'probe_from':first,'representation_to':second,'concept':'RR_utility',
                'unaligned_auroc':float(roc_auc_score(y[test],model.predict_proba(other[test])[:,1])),
                'train_patient_aligned_auroc':float(roc_auc_score(y[test],score)),
                'alignment_scope':'orthogonal Procrustes fitted only on paired policy-training-patient representations'})
    write(folder/'similarity.json',{'status':'Completed','rows':similarity,'linear_probe_transfer':transfer})
    return data,selected,representations


def consistency(protocol,fold):
    source=source_for(protocol,fold);folder=ARTIFACTS/'representation_v2'/protocol/f'fold{fold}';data=states(source,folder);selected=policies(protocol,fold,folder,data)
    values={};mask=data['mask'];test=data['role']==1;rows=[];paths={};transitions={};behavior=[];vocabulary={}
    for name,policy in selected:
        if not name.startswith(tuple(ALGORITHMS)):continue
        with torch.inference_mode():q=policy.model(torch.from_numpy(data['X'])).mean(-1).numpy()
        values[name]=q
        predictions=read_predictions(ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/evaluation'/f'M_{name}')
        outer=indices_for(source,'outer_evaluation')
        assert [r['heartbeat_id'] for r in predictions]==[str(source.ids[i]) for i in outer]
        encoded=[];matrix=np.zeros((9,9),int)
        for row in predictions:
            key=tuple(row['path']);vocabulary.setdefault(key,len(vocabulary));encoded.append(vocabulary[key])
            for a,b in zip(key,key[1:]):matrix[NAMES.index(a),NAMES.index(b)]+=1
        paths[name]=np.array(encoded);denominator=matrix.sum(1,keepdims=True)
        transitions[name]=np.divide(matrix,denominator,out=np.zeros_like(matrix,float),where=denominator>0)
        write(ARTIFACTS/'policy_consistency_v2'/protocol/f'fold{fold}'/(name+'_transitions.json'),{'counts':matrix.tolist(),'probabilities':transitions[name].tolist(),'actions':NAMES})
        for k,c in enumerate(source.manifest['classes']):
            group=[r for r in predictions if r['label']==k]
            if not group:continue
            behavior.append({'policy':name,'Class':c,'n':len(group),'early_acceptance':np.mean([r['accepted'] and r['tool_calls']<=1 for r in group]),
                'early_abstention':np.mean([not r['accepted'] and r['tool_calls']<=1 for r in group]),
                'RR_acquisition':np.mean(['ANALYZE_RR' in r['path'] for r in group]),
                'morphology_acquisition':np.mean(['ANALYZE_MORPHOLOGY' in r['path'] for r in group]),
                'incorrect_acceptance':np.mean([r['accepted'] and r['prediction']!=r['label'] for r in group]),'abstention':np.mean([not r['accepted'] for r in group])})
    for a,b in combinations(values,2):
        qa=np.where(mask,values[a],-np.inf);qb=np.where(mask,values[b],-np.inf);aa=qa.argmax(1);ab=qb.argmax(1)
        topa=np.zeros_like(mask);topb=np.zeros_like(mask);topa[np.arange(len(mask))[:,None],qa.argsort(1)[:,-2:]]=True;topb[np.arange(len(mask))[:,None],qb.argsort(1)[:,-2:]]=True
        topa&=mask;topb&=mask;rank_a=rankdata(qa,axis=1);rank_b=rankdata(qb,axis=1);count=mask.sum(1)
        ca=(rank_a-(rank_a*mask).sum(1)[:,None]/count[:,None])*mask;cb=(rank_b-(rank_b*mask).sum(1)[:,None]/count[:,None])*mask
        den=np.sqrt((ca*ca).sum(1)*(cb*cb).sum(1));corr=np.divide((ca*cb).sum(1),den,out=np.full(len(mask),np.nan),where=den>0)
        pa=softmax(qa,axis=1);pb=softmax(qb,axis=1);middle=(pa+pb)/2
        js=.5*np.sum(pa*(np.log(np.maximum(pa,1e-12))-np.log(np.maximum(middle,1e-12)))+pb*(np.log(np.maximum(pb,1e-12))-np.log(np.maximum(middle,1e-12))),1)
        matrix_den=np.linalg.norm(transitions[a])*np.linalg.norm(transitions[b])
        rows.append({'policy_a':a,'policy_b':b,'states':int(test.sum()),'top1_agreement':float(np.mean((aa==ab)[test])),
            'full_outer_path_exact_agreement':float(np.mean(paths[a]==paths[b])),
            'transition_cosine_similarity':float(np.sum(transitions[a]*transitions[b])/matrix_den) if matrix_den>0 else None,
            'top2_overlap':float(np.mean(((topa&topb).sum(1)/np.minimum(2,count))[test])),
            'q_rank_correlation':float(np.nanmean(corr[test])) if np.isfinite(corr[test]).any() else None,'q_softmax_jsd_temperature1':float(js[test].mean()),
            'class_conditioned_agreement':{c:float(np.mean((aa==ab)[test&(data['label']==k)])) if np.any(test&(data['label']==k)) else None for k,c in enumerate(source.manifest['classes'])}})
    output=ARTIFACTS/'policy_consistency_v2'/protocol/f'fold{fold}'
    write(output/'summary.json',{'status':'Completed','rows':rows,'scope':'same legally reconstructed held-out-patient states; Q-softmax is a functional comparison, not clinical probability'})
    pd.DataFrame(behavior).to_csv(output/'class_behavior.csv',index=False)
    pd.DataFrame([{k:v for k,v in row.items() if not isinstance(v,dict)} for row in rows]).to_csv(output/'agreement.csv',index=False)


def conditional_transitions(protocol,fold):
    source=source_for(protocol,fold);folder=ARTIFACTS/'representation_v2'/protocol/f'fold{fold}';data=states(source,folder)
    scaler=StandardScaler().fit(data['X'][data['role']==0]);clusters=KMeans(n_clusters=8,n_init=10,random_state=42).fit(scaler.transform(data['X'][data['role']==0]))
    joblib.dump((scaler,clusters),folder/'state_clusters.joblib')
    quality_threshold=float(np.median(source.arrays['tool_5'][indices_for(source,'policy_train'),0]))
    entropy=data['X'][(data['role']==0)&(data['X'][:,69]>0),69];entropy_threshold=float(np.median(entropy)) if len(entropy) else .5
    records=[]
    for directory in sorted((ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/evaluation').glob('M_*/trajectories')):
        counts={};state_matrix=np.zeros((8,8),int);conditions={'class':{},'entropy':{},'quality':{},'budget':{}}
        for path in sorted(directory.glob('batch_*.npz')):
            with np.load(path,allow_pickle=False) as z:
                order=np.lexsort((z['step'],z['source_index']));x=z['states'][order];actions=z['actions'][order];case=z['source_index'][order];labels=z['ground_truth'][order]
            current=clusters.predict(scaler.transform(x));pairs=np.flatnonzero(case[:-1]==case[1:])
            for i in pairs:
                a,b=int(actions[i]),int(actions[i+1]);state_matrix[current[i],current[i+1]]+=1
                groups={'class':source.manifest['classes'][labels[i]],
                    'entropy':'unobserved' if not np.any(x[i,[62,63,64,66]]) else ('high' if x[i,69]>=entropy_threshold else 'low'),
                    'quality':'unobserved' if x[i,67]==0 else ('high_feature' if x[i,23]>=quality_threshold else 'low_feature'),
                    'budget':'low' if x[i,72]<=.2 else 'middle' if x[i,72]<=.5 else 'high'}
                for category,value in groups.items():
                    matrix=conditions[category].setdefault(value,np.zeros((9,9),int));matrix[a,b]+=1
        item={'policy':directory.parent.name,'conditions':{key:{label:matrix.tolist() for label,matrix in value.items()} for key,value in conditions.items()},
            'cluster_transitions':state_matrix.tolist(),'entropy_threshold_fit_train':entropy_threshold,'quality_feature_threshold_fit_train':quality_threshold}
        records.append(item)
    write(ARTIFACTS/'policy_consistency_v2'/protocol/f'fold{fold}/conditional_transitions.json',{'status':'Completed','rows':records,
        'scope':'all actual native-policy trajectories; conditions use observed evidence only; 8 clusters fitted on policy-training-patient states'})


class InterventionNetwork(torch.nn.Module):
    def __init__(self,base,direction,mean,sigma,mode,dose=0.,random_direction=None):
        super().__init__();self.base=base;self.mode=mode;self.dose=dose;self.sigma=sigma
        self.register_buffer('direction',torch.tensor(direction,dtype=torch.float32));self.register_buffer('center',torch.tensor(mean,dtype=torch.float32))
        self.register_buffer('random_direction',torch.tensor(random_direction if random_direction is not None else direction,dtype=torch.float32))
    def forward(self,x):
        h=self.base.features(x);centered=h-self.center
        if self.mode=='projection':h=h-(centered@self.direction)[:,None]*self.direction
        elif self.mode=='activation':h=h+self.dose*self.sigma*self.direction
        elif self.mode=='random_projection':h=h-(centered@self.random_direction)[:,None]*self.random_direction
        elif self.mode=='equal_norm_projection':h=h-(centered@self.direction)[:,None]*self.random_direction
        elif self.mode=='random_activation':h=h+self.dose*self.sigma*self.random_direction
        return self.base.head(h).reshape(-1,self.base.actions,self.base.quantiles)


def stable_rr_concept(protocol):
    seed_success=0;fold_success=0;available=[]
    for fold in range(5):
        path=ARTIFACTS/'representation_v2'/protocol/f'fold{fold}/probe_results.json'
        if not path.exists():continue
        for row in read(path)['rows']:
            if row['layer']=='h2' and row['concept']=='RR_utility' and row['policy'].startswith('double_dqn_seed'):
                success=row.get('validation_auroc',0)>=.6 and row.get('incremental_validation_auroc_over_raw',-1)>=.02
                if fold==0:seed_success+=int(success)
                if row['policy']=='double_dqn_seed42':fold_success+=int(success)
                available.append({'fold':fold,'policy':row['policy'],'success':success,'validation_auroc':row.get('validation_auroc'),'incremental_validation_auroc':row.get('incremental_validation_auroc_over_raw')})
    return {'stable':seed_success>=3 and fold_success>=3,'seed_successes_of_5':seed_success,'fold_successes_of_5':fold_success,
        'criterion':'Own development-validation patients only: RR utility h2 AUROC>=.60 and increment over raw>=.02 in at least3/5 seeds on fold0 and3/5 folds for seed42; outer probe performance is not used for the stability gate',
        'rows':available}


def interventions(protocol,fold):
    source=source_for(protocol,fold);folder=ARTIFACTS/'representation_v2'/protocol/f'fold{fold}';data=states(source,folder)
    output=ARTIFACTS/'intervention_v2'/protocol/f'fold{fold}';outer=indices_for(source,'outer_evaluation');records=[];stability=stable_rr_concept(protocol)
    test=data['role']==1;fit=data['role']==0;seeds=SEEDS if fold==0 else [42]
    for seed in seeds:
        name=f'double_dqn_seed{seed}';probe_path=folder/f'probe_{name}_h2_RR_utility.joblib'
        if not probe_path.exists():
            records.append({'policy':name,'status':'UnsupportedObjectiveContrast','concept':'RR_utility'});continue
        checkpoint=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/name/'best.pt';policy=NeuralPolicy.load(checkpoint)
        with np.load(folder/(name+'_representations.npz'),allow_pickle=False) as z:h=z['h2']
        model=joblib.load(probe_path);direction=model.named_steps['logisticregression'].coef_[0]/model.named_steps['standardscaler'].scale_
        norm=float(np.linalg.norm(direction))
        if norm<1e-10:
            records.append({'policy':name,'status':'ZeroProbeDirection','concept':'RR_utility'});continue
        direction/=norm;center=h[fit].mean(0);sigma=max(1e-6,float(np.std((h[fit]-center)@direction)))
        output.mkdir(parents=True,exist_ok=True);np.savez_compressed(output/(name+'_direction.npz'),direction=direction,center=center,projection_std=sigma)
        baseline,base_rows=evaluate_batch(policy,source,outer)
        with torch.inference_mode():base_q=policy.model(torch.from_numpy(data['X'][test])).mean(-1).numpy()
        rng=np.random.default_rng(42);specs=[('projection',0.,None,-1)]
        specs += [('activation',dose,None,-1) for dose in (-2.,-1.,-.5,0.,.5,1.,2.)]
        for control in range(5):
            random=rng.normal(size=len(direction));random/=np.linalg.norm(random)
            specs += [('random_projection',0.,random,control),('equal_norm_projection',0.,random,control),
                ('random_activation',-1.,random,control),('random_activation',1.,random,control)]
        for mode,dose,random,control in specs:
            identifier=f'{name}_{mode}_dose{dose}_control{control}';path=output/(identifier+'.json')
            if path.exists():records.append(read(path));continue
            intervened=NeuralPolicy(InterventionNetwork(policy.model,direction,center,sigma,mode,dose,random))
            metrics,predictions=evaluate_batch(intervened,source,outer)
            with torch.inference_mode():q=intervened.model(torch.from_numpy(data['X'][test])).mean(-1).numpy()
            mask=data['mask'][test];delta=q-base_q;base_action=np.where(mask,base_q,-np.inf).argmax(1);new_action=np.where(mask,q,-np.inf).argmax(1)
            groups=sorted(baseline['patients']);stats=paired_stats([metrics['patients'][g]['average_reward'] for g in groups],[baseline['patients'][g]['average_reward'] for g in groups])
            row={'status':'Completed','protocol':protocol,'fold':fold,'seed':seed,'policy':name,'mode':mode,'dose':dose,'random_control':control,
                'concept':'RR_utility','stable_candidate':stability['stable'],'interpretation_scope':'prespecified functional test with development stability support' if stability['stable'] else 'exploratory functional perturbation; preregistered stability criterion not satisfied',
                'coverage':metrics['coverage'],'risk':metrics['selective_risk'],'macro_f1':metrics['macro_f1'],'mean_reward':metrics['average_reward'],
                'mean_cost':metrics['average_cost'],'baseline_coverage':baseline['coverage'],'baseline_risk':baseline['selective_risk'],
                'baseline_reward':baseline['average_reward'],'reward_delta':metrics['average_reward']-baseline['average_reward'],
                'action_change_rate_common_states':float(np.mean(base_action!=new_action)),
                'q_deltas':{NAMES[a]:float(delta[mask[:,a],a].mean()) if mask[:,a].any() else None for a in range(9)},
                'nontarget_q_absolute_delta':float(np.mean(np.abs(delta[:,[0,1,2,5,6]]))),
                'nontarget_q_absolute_delta_legal':float(np.mean(np.abs(delta[:,[0,1,2,5,6]])[mask[:,[0,1,2,5,6]]])),
                'RR_acquisition':float(np.mean(['ANALYZE_RR' in r['path'] for r in predictions])),
                'baseline_RR_acquisition':float(np.mean(['ANALYZE_RR' in r['path'] for r in base_rows])),
                'Fusion_acquisition':float(np.mean(['RUN_FUSION' in r['path'] for r in predictions])),
                'baseline_Fusion_acquisition':float(np.mean(['RUN_FUSION' in r['path'] for r in base_rows])),
                'patient_paired_utility':stats,'checkpoint_sha256':sha256(checkpoint),'probe_sha256':sha256(probe_path),
                'direction_fit_patients':sorted(set(data['patient'][fit])),'evaluated_patients':len(groups),'evaluated_beats':len(outer)}
            write(path,row);records.append(row)
            with gzip.open(output/(identifier+'_predictions.json.gz'),'wt',encoding='utf-8') as handle:json.dump(predictions,handle,ensure_ascii=False,allow_nan=False)
    tested=[r for r in records if r.get('status')=='Completed'];adjusted=holm([r['patient_paired_utility']['wilcoxon_p'] for r in tested])
    for row,value in zip(tested,adjusted):row['holm_adjusted_p_within_fold']=value
    write(output/'summary.json',{'status':'Completed','stability':stability,'rows':records,
        'scope':'all natural outer beats; interventions change hidden decision computation only; actual classifiers/evidence remain fixed; random/equal-norm controls and 7 doses',
        'limitation':'Hidden projections can leave the training representation manifold; functional effects are not evidence of medical causal mechanisms.'})


def main():
    p=argparse.ArgumentParser();p.add_argument('--protocol',choices=['nsv','nsvf'],default='nsvf');p.add_argument('--folds',nargs='+',type=int,default=list(range(5)));p.add_argument('--stage',choices=['states','consistency','representation','intervention','all'],default='all');a=p.parse_args()
    require_final_main();torch.set_num_threads(2)
    with threadpool_limits(limits=2):
        for fold in a.folds:
            if a.stage=='states':states(source_for(a.protocol,fold),ARTIFACTS/'representation_v2'/a.protocol/f'fold{fold}')
            if a.stage in ('representation','all'):representation(a.protocol,fold)
            if a.stage in ('consistency','all'):
                consistency(a.protocol,fold);conditional_transitions(a.protocol,fold)
        if a.stage in ('intervention','all'):
            for fold in a.folds:interventions(a.protocol,fold)


if __name__=='__main__':main()
