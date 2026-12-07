"""Independent row-level recomputation. Does not import production metric functions."""
import json
import numpy as np
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..data.patient_split import indices_for
from ..envs.action_registry import NAMES,COSTS
from .run_nested_cv import source_for
from .evaluate_nested import read_predictions


def recompute(rows,k):
    n=len(rows);a=[r for r in rows if r['accepted']];matrix=np.zeros((k,k),int)
    for r in a:
        assert r['prediction']==int(np.argmax(r['probabilities']))
        matrix[r['label'],r['prediction']]+=1
    tp=matrix.diagonal();actual=matrix.sum(1);pred=matrix.sum(0)
    recall=np.divide(tp,actual,out=np.zeros(k,float),where=actual>0)
    f1=np.divide(2*tp,actual+pred,out=np.zeros(k,float),where=(actual+pred)>0)
    result={'sample_count':n,'accepted_count':len(a),'coverage':len(a)/n,
        'selective_risk':1-float(tp.sum())/len(a) if a else None,
        'macro_f1':float(f1.mean()) if a else None,'balanced_accuracy':float(recall[actual>0].mean()) if a else None,
        'average_cost':float(sum(r['cost'] for r in rows)/n),'average_reward':float(sum(r['reward'] for r in rows)/n),
        'average_tool_calls':sum(r['tool_calls'] for r in rows)/n}
    if a:
        p=np.array([r['probabilities'][:k] for r in a]);y=np.array([r['label'] for r in a]);conf=p.max(1)
        err=(p.argmax(1)!=y).astype(float);ordered=err[np.argsort(-conf,kind='stable')]
        result['aurc_accepted']=float(np.mean(np.cumsum(ordered)/np.arange(1,len(a)+1)))
        result['brier_accepted']=float(np.mean(np.sum((p-np.eye(k)[y])**2,axis=1)))
        ece=0.
        for j in range(10):
            ids=(conf>=j*.1)&((conf<((j+1)/10)) if j<9 else (conf<=1))
            if ids.any():ece+=ids.sum()/len(a)*abs(conf[ids].mean()-(1-err[ids]).mean())
        result['ece_accepted']=float(ece)
    return result


def compare(saved,actual,context):
    for key,value in actual.items():
        if value is None:assert saved.get(key) is None,(context,key)
        else:assert np.isclose(saved[key],value,atol=1e-10,rtol=1e-8),(context,key,saved[key],value)


def verify(path):
    value=read(path);source=source_for(value['protocol'],value['outer_fold']);k=len(source.manifest['classes'])
    assert value['cache_sha256']==source.manifest['cache_sha256']
    assert value['split_sha256']==source.manifest['split_sha256']
    outer=indices_for(source,'outer_evaluation');expected={str(source.ids[i]) for i in outer}
    lookup={str(source.ids[i]):int(i) for i in outer};costs=value.get('env_config',{}).get('costs',COSTS)
    reward=value.get('reward') or {'correct':1.,'incorrect':2.,'abstention':.3,'cost_lambda':1.}
    for filename,key in (('predictions.json','native'),('forced_predictions.json','forced')):
        rows=read_predictions(path.parent,filename);assert len(rows)==len(expected) and {r['heartbeat_id'] for r in rows}==expected
        for row in rows:
            index=lookup[row['heartbeat_id']];assert row['label']==source.label(index) and row['patient_group']==str(source.groups[index])
            executed=[]
            for name in row['path']:
                action=NAMES.index(name)
                if action<7:
                    assert action not in executed
                    if action==4:assert 3 in executed
                    executed.append(action)
            assert np.isclose(row['cost'],sum(costs[a] for a in executed)) and row['tool_calls']==len(executed)
            terminal=(reward['correct'] if row['prediction']==row['label'] else -reward['incorrect']) if row['accepted'] else -reward['abstention']
            assert np.isclose(row['reward'],terminal-reward['cost_lambda']*row['cost'])
        compare(value[key],recompute(rows,k),str(path)+'/'+key)
        for patient,saved in value[key]['patients'].items():compare(saved,recompute([r for r in rows if r['patient_group']==patient],k),str(path)+'/'+patient)
        if key=='forced':assert all(r['accepted'] for r in rows)
    return {'path':str(path.relative_to(ROOT).as_posix()),'sha256':sha256(path),'status':'Verified','samples':len(expected)}


def main():
    records=[]
    for path in sorted(ARTIFACTS.glob('nested_v2/*/fold*/evaluation/*/metrics.json')):records.append(verify(path))
    write(ARTIFACTS/'formal_summary/independent_verification.json',{'status':'Completed' if records else 'Planned','verified_runs':len(records),
        'records':records,'scope':'independent confusion, risk, calibration, reward, patient metrics and legal paths; no production metric import'})
    print(json.dumps({'verified_runs':len(records)}))


if __name__=='__main__':main()
