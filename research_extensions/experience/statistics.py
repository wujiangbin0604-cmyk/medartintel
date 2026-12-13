from __future__ import annotations
import numpy as np
from sklearn.metrics import accuracy_score, f1_score, balanced_accuracy_score, precision_recall_fscore_support, confusion_matrix


def metrics(traces):
    y = np.array([t['ground_truth'] for t in traces])
    pred = np.array([-1 if t['abstained'] else t['final_prediction'] for t in traces])
    accepted = pred >= 0
    precision, recall, f1, support = precision_recall_fscore_support(y, pred, labels=[0, 1], zero_division=0)
    v = y == 1
    confidences = np.array([max([max(p) for p in t['model_predictions'].values()] or [0.]) for t in traces])
    curve = []
    for threshold in np.linspace(0, 1, 21):
        keep = accepted & (confidences >= threshold)
        curve.append({'threshold': float(threshold), 'coverage': float(keep.mean()),
                      'risk': float(np.mean(y[keep] != pred[keep])) if keep.any() else None})
    return {'n': len(y), 'patients': len({t['patient_id'] for t in traces}),
            'accuracy': float(accuracy_score(y, pred)), 'macro_f1': float(f1_score(y, pred, labels=[0,1], average='macro', zero_division=0)),
            'balanced_accuracy': float(np.mean(recall)), 'abnormal_recall': float(np.mean(pred[v] == 1)) if v.any() else None,
            'abnormal_miss_rate': float(np.mean(pred[v] == 0)) if v.any() else None,
            'abnormal_unresolved_rate': float(np.mean(pred[v] != 1)) if v.any() else None,
            'abstention_rate': float((~accepted).mean()), 'coverage': float(accepted.mean()),
            'accepted_risk': float(np.mean(y[accepted] != pred[accepted])) if accepted.any() else None,
            'per_class': [{'label': c, 'precision': float(precision[i]), 'recall': float(recall[i]), 'f1': float(f1[i]), 'support': int(support[i])} for i,c in enumerate(['N','V'])],
            'confusion_matrix_N_V_abstain': [[int(np.sum((y==c)&(pred==p))) for p in [0,1,-1]] for c in [0,1]],
            'risk_coverage': curve,
            **{k: float(np.mean([t[k] for t in traces])) for k in ['model_calls','tool_calls','decision_steps','decision_cost','inference_time_ms','retrieval_time_ms','cached_model_latency_ms']},
            'latency_p50_ms': float(np.percentile([t['inference_time_ms'] for t in traces],50)),
            'latency_p95_ms': float(np.percentile([t['inference_time_ms'] for t in traces],95))}


def paired_patient_test(a, b, repetitions=1000, seed=0):
    """Pair by beat and seed; resample whole patients, never individual beats."""
    def key(t):
        return (t['beat_id'], t['seed'])
    aa, bb = {key(t):t for t in a}, {key(t):t for t in b}
    if set(aa) != set(bb):
        raise ValueError('Paired test requires identical beats and seeds')
    patients = sorted({t['patient_id'] for t in a})
    blocks = {}
    for patient in patients:
        keys = [k for k,v in aa.items() if v['patient_id']==patient]
        blocks[patient] = ([aa[k] for k in keys], [bb[k] for k in keys])
    fields = ['accuracy','macro_f1','abnormal_recall','decision_cost']
    def sufficient(traces):
        matrix=np.zeros((2,3),dtype=float)
        for t in traces:
            matrix[t['ground_truth'],2 if t['abstained'] else t['final_prediction']]+=1
        return np.r_[matrix.ravel(),sum(t['decision_cost'] for t in traces)]
    def scores(v):
        cm=v[:6].reshape(2,3); n=cm.sum(); tp=np.diag(cm[:,:2]); actual=cm.sum(1); predicted=cm[:,:2].sum(0)
        f1=np.divide(2*tp,actual+predicted,out=np.zeros(2),where=(actual+predicted)>0)
        return np.array([tp.sum()/n,f1.mean(),tp[1]/actual[1] if actual[1] else np.nan,v[-1]/n])
    def difference(x,y):
        return scores(y)-scores(x)
    totals=(sufficient(a),sufficient(b))
    effect = difference(*totals)
    sufficient_blocks={p:(sufficient(x),sufficient(y)) for p,(x,y) in blocks.items()}
    rng = np.random.default_rng(seed)
    boot=[]
    for _ in range(repetitions):
        selection = rng.choice(patients,len(patients),replace=True)
        x=sum((sufficient_blocks[p][0] for p in selection)); y=sum((sufficient_blocks[p][1] for p in selection))
        boot.append(difference(x,y))
    boot=np.asarray(boot)
    patient_deltas=[difference(*sufficient_blocks[p]).tolist() for p in patients]
    # Exact paired patient sign-flip test for accuracy (all configurations for small P).
    d=np.asarray([x[0] for x in patient_deltas])
    if len(d)<=16:
        signs=1-2*((np.arange(2**len(d))[:,None] >> np.arange(len(d))) & 1)
        p=float(np.mean(np.abs((signs*d).mean(1)) >= abs(d.mean())-1e-12))
    else:
        p=float((1+np.sum(np.abs((rng.choice([-1,1],(10000,len(d)))*d).mean(1))>=abs(d.mean())))/10001)
    permutation_p={}
    delta_array=np.asarray([[np.nan if v is None else v for v in x] for x in patient_deltas])
    for j,k in enumerate(fields):
        dj=delta_array[:,j];dj=dj[np.isfinite(dj)]
        if not len(dj):permutation_p[k]=1.;continue
        if len(dj)<=16:
            sj=1-2*((np.arange(2**len(dj))[:,None] >> np.arange(len(dj))) & 1)
            permutation_p[k]=float(np.mean(np.abs((sj*dj).mean(1))>=abs(dj.mean())-1e-12))
        else:permutation_p[k]=1.
    result={'patients':patients,'patient_count':len(patients),'p_accuracy_patient_permutation':p,'p_patient_permutation':permutation_p,
            'patient_deltas':{p:[None if not np.isfinite(v) else v for v in d] for p,d in zip(patients,patient_deltas)}, 'method':'paired patient-cluster bootstrap; paired patient sign permutation',
            'repetitions':repetitions,'seed':seed}
    for i,k in enumerate(fields):
        finite=boot[:,i][np.isfinite(boot[:,i])]
        result[k]={'effect':None if not np.isfinite(effect[i]) else float(effect[i]),
                   'ci95':np.percentile(finite,[2.5,97.5]).tolist() if len(finite) else [None,None]}
    return result


def holm(pvalues):
    order=np.argsort(pvalues); adjusted=np.zeros(len(order)); prev=0.
    for rank,i in enumerate(order):
        prev=max(prev,min(1.,pvalues[i]*(len(order)-rank))); adjusted[i]=prev
    return adjusted.tolist()
