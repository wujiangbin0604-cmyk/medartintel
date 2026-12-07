"""Prespecified coverage-constrained patient partitions and nested cross-fit lineage."""
import hashlib
import json
import numpy as np
from sklearn.model_selection import GroupKFold,StratifiedGroupKFold,LeaveOneGroupOut
from ..common import ROOT,ARTIFACTS,read,write,sha256
from research_extensions.rhythm_fusion.src.data import load


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


_COUNT_CACHE={}


def supports(data,groups,classes):
    key=id(data)
    if key not in _COUNT_CACHE:
        _COUNT_CACHE[key]={g:np.bincount(data['label'][data['subject_group']==g],minlength=4) for g in set(data['subject_group'])}
    values=[_COUNT_CACHE[key][g] for g in groups]
    return (np.sum(values,axis=0) if values else np.zeros(4,dtype=int))[:len(classes)].astype(int).tolist()


def constrained_folds(data,folds,seed):
    groups=sorted(set(data['subject_group']))
    counts=np.array([supports(data,[g],'NSVF') for g in groups])
    rng=np.random.default_rng(seed)
    # Deterministic rare-first allocation. Optimize counts, not any model metric.
    rarity=(counts>0)/np.maximum((counts>0).sum(0),1)
    order=sorted(range(len(groups)),key=lambda i:(-float(rarity[i].sum()),-int(counts[i,3]),rng.random()))
    assignments=[[] for _ in range(folds)];totals=np.zeros((folds,4));sizes=np.zeros(folds)
    targets=np.maximum(counts.sum(0)/folds,1)
    for i in order:
        scores=[]
        for f in range(folds):
            tmp=totals.copy();tmp[f]+=counts[i]
            s=sizes.copy();s[f]+=1
            score=float(np.mean(np.std(tmp/targets,axis=0)))+.1*float(np.std(s/(len(groups)/folds)))
            scores.append(score)
        f=int(np.argmin(scores));assignments[f].append(groups[i]);totals[f]+=counts[i];sizes[f]+=1
    return [sorted(g) for g in assignments]


def roles(data,outer,classes,seed):
    available=sorted(set(data['subject_group'])-set(outer))
    rng=np.random.default_rng(seed)
    # Select three validation/calibration patients by count-only search.
    # Both roles and remaining cross-fit pool must contain all task classes.
    best=None
    for _ in range(4000):
        order=rng.permutation(available).tolist()
        validation,calibration,pool=order[:4],order[4:8],order[8:]
        vv,cc,pp=[np.array(supports(data,g,classes)) for g in (validation,calibration,pool)]
        if min(vv.min(),cc.min(),pp.min())<1:continue
        objective=float(np.sum(np.log1p(vv))+np.sum(np.log1p(cc)))
        if best is None or objective>best[0]:best=(objective,validation,calibration,pool)
    if best is None:raise ValueError('Cannot form patient-isolated validation/calibration with task coverage')
    _,validation,calibration,pool=best
    # Three inner folds: each row is predicted exclusively by a model excluding its patient.
    subset=np.flatnonzero(np.isin(data['subject_group'],pool))
    y=data['label'][subset];g=data['subject_group'][subset]
    inner=[]
    for fit,held in StratifiedGroupKFold(3,shuffle=True,random_state=seed).split(np.zeros(len(y)),y,g):
        fit_groups=sorted(set(g[fit]));held_groups=sorted(set(g[held]))
        if min(supports(data,fit_groups,classes))<1:raise ValueError('Inner fitting fold missing task class')
        inner.append({'fit_patients':fit_groups,'heldout_patients':held_groups})
    return {'policy_train':sorted(pool),'policy_validation':sorted(validation),'calibration':sorted(calibration),
            'outer_evaluation':sorted(outer),'inner_crossfit':inner,'base_final_fit':sorted(pool),
            'base_training_definition':'cross-fit fit subsets for RL OOF; final fit pool for validation/calibration/outer only'}


def verify(protocol):
    seen=set()
    for fold in protocol['folds']:
        p=fold['partitions']
        sets=[set(p[k]) for k in ('policy_train','policy_validation','calibration','outer_evaluation')]
        if any(a&b for i,a in enumerate(sets) for b in sets[i+1:]):raise ValueError('Patient leakage across roles')
        if seen&sets[3]:raise ValueError('Outer patient evaluated twice')
        seen|=sets[3]
        inner_seen=set()
        for cf in p['inner_crossfit']:
            fit,held=set(cf['fit_patients']),set(cf['heldout_patients'])
            if fit&held or (fit|held)!=sets[0] or (fit|held)&(sets[1]|sets[2]|sets[3]):raise ValueError('Cross-fit leakage')
            if inner_seen&held:raise ValueError('Duplicate OOF patient')
            inner_seen|=held
        if inner_seen!=sets[0]:raise ValueError('Incomplete OOF coverage')
        if min(fold['supports']['policy_train'])<1:raise ValueError('RL task class unsupported')
    return True


def main():
    data=load();output=ARTIFACTS/'patient_splits';output.mkdir(parents=True,exist_ok=True)
    y,g=data['label'],data['subject_group'];comparisons=[]
    candidates={
        'StratifiedGroupKFold': [sorted(set(g[e])) for _,e in StratifiedGroupKFold(5,shuffle=True,random_state=20261207).split(np.zeros(len(y)),y,g)],
        'GroupKFold':[sorted(set(g[e])) for _,e in GroupKFold(5).split(np.zeros(len(y)),y,g)],
        'ConstrainedGroupKFold':constrained_folds(data,5,20261207)}
    for method,folds in candidates.items():
        comparisons.append({'method':method,'folds':5,'outer_supports':[supports(data,s,'NSVF') for s in folds],
                            'F_evaluable_folds':sum(supports(data,s,'NSVF')[3]>0 for s in folds)})
    comparisons.append({'method':'LeaveOnePatientGroupOut','folds':len(set(g)),
                        'F_evaluable_folds':sum(supports(data,[s],'NSVF')[3]>0 for s in set(g)),
                        'selection':'not selected: many single-patient folds lack rare classes'})
    write(output/'candidate_comparison.json',comparisons)
    # Select constrained allocation by prespecified complete support, then build roles.
    chosen=candidates['ConstrainedGroupKFold']
    if not all(min(supports(data,s,'NSVF'))>0 for s in chosen):
        chosen=candidates['StratifiedGroupKFold']
    if not all(min(supports(data,s,'NSVF'))>0 for s in chosen):raise ValueError('Five-fold complete task coverage infeasible')
    for name,classes in [('nsv','NSV'),('nsvf','NSVF')]:
        folds=[]
        for f,outer in enumerate(chosen):
            p=roles(data,outer,classes,20261207+f)
            counts={k:supports(data,v,classes) for k,v in p.items() if isinstance(v,list) and k!='inner_crossfit'}
            folds.append({'outer_fold':f,'partitions':p,'supports':counts})
        protocol={'version':'nested_patient_v2','protocol':name,'classes':list(classes),'outer_folds':5,'inner_folds':3,
                  'split_seed':20261207,'folds':folds,'source_sha256':sha256(ROOT/'research_extensions/rhythm_fusion/data/development.npz'),
                  'selection':'count-only constrained allocation; no model predictions used','test_policy':'original V6 test excluded',
                  'base_epochs':12,'base_seed':20261207,'seeds':[42,123,2026,3407,9527],
                  'classification':'equal mean of acquired per-model temperature-calibrated probabilities',
                  'budget_selection':'development-only pilot at 25k/50k/100k; stop rule declared before outer evaluation'}
        verify(protocol);protocol['split_sha256']=digest(protocol)
        path=output/f'{name}_nested_v2.json'
        if path.exists() and read(path)!=protocol:raise ValueError('Locked split differs; use a new version')
        write(path,protocol)
        print(name,[(f['supports']['policy_train'],f['supports']['outer_evaluation']) for f in folds],flush=True)
    (ROOT/'docs/rl_agent/PATIENT_SPLIT_PROTOCOL_V2.md').write_text(
      '# V2患者独立协议\n\n五外层、三内层cross-fit。固定seed20261207，按类别计数约束选患者，不能按模型表现挑折。\n'
      '37个开发患者全部恰好外层评价一次；每折4个RL验证患者、4个独立校准患者，其余为cross-fit训练池。\n'
      '内层模型排除当前OOF患者及全部外层/验证/校准患者；最终模型只拟合训练池。\n'
      'NSV与NSVF各自重新拟合分类器，记录独立概率、模型、缓存与指标。NSV输入的第四概率通道恒为0。\n'
      '支持度、患者列表、来源和hash见results/rl_agent/patient_splits。少F的折报告support和不确定性，不把零support recall=0纳入可评价类别平均。\n',encoding='utf-8')


if __name__=='__main__':main()
