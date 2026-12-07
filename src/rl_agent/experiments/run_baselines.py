"""Nested development-fitted baselines with no outer-label access during fitting."""
import joblib
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from ..common import write,read,sha256
from ..data.patient_split import indices_for
from ..policies.baselines import FixedPolicy,RulePolicy,RandomPolicy
from ..policies.supervised import FittedPolicy
from .counterfactual import training_state_targets
from .batch_evaluation import evaluate_batch
from .expected_dp import fit_expected


def fit_baselines(source,folder):
    folder.mkdir(parents=True,exist_ok=True)
    if not (folder/'manifest.json').exists():
        pool=indices_for(source,'policy_train');rng=np.random.default_rng(20261207)
        # Class-stratified training cases, only from the policy fitting patients.
        selected=[]
        for k in range(len(source.manifest['classes'])):
            ids=pool[source.arrays['label'][pool]==k]
            selected.extend(rng.choice(ids,min(150,len(ids)),replace=False).tolist())
        x,targets,gains=training_state_targets(source,np.array(selected),states_per_beat=8)
        for name,y in [('supervised',targets),('greedy',gains)]:
            model=ExtraTreesRegressor(n_estimators=64,max_depth=14,min_samples_leaf=5,n_jobs=2,random_state=42)
            model.fit(x,y);joblib.dump(model,folder/f'{name}.joblib')
        write(folder/'manifest.json',{'status':'Completed','cache_sha256':source.manifest['cache_sha256'],
           'fitting_patients':source.manifest['protocol']['partitions']['policy_train'],'training_cases':len(selected),'training_states':len(x),
           'supervised_target':'complete-subset empirical continuation utility, regressed from observed states; not per-case oracle at inference',
           'hashes':{n:sha256(folder/n) for n in ('supervised.joblib','greedy.joblib')}})
    provenance=read(folder/'manifest.json')
    if provenance['cache_sha256']!=source.manifest['cache_sha256']:raise ValueError('Baseline cache mismatch')
    for name,value in provenance['hashes'].items():
        if sha256(folder/name)!=value:raise ValueError('Baseline checkpoint mismatch')
    return FittedPolicy(joblib.load(folder/'greedy.joblib'),True),FittedPolicy(joblib.load(folder/'supervised.joblib'))


def methods(source,folder):
    greedy,supervised=fit_baselines(source,folder)
    choices=[('B01_LR',FixedPolicy((2,))),('B02_RF',FixedPolicy((1,))),('B03_CNN',FixedPolicy((0,))),
             ('B04_Fusion',FixedPolicy((3,4))),('B05_Ensemble',FixedPolicy((0,1,2,3,4))),
             ('B06_AllTools',FixedPolicy((0,1,2,3,4,5,6))),('B07_Random',RandomPolicy(42))]
    validation=indices_for(source,'policy_validation')
    candidates=[]
    for threshold in (.5,.6,.7,.8,.85,.9,.95):
        result,_=evaluate_batch(RulePolicy(threshold),source,validation)
        candidates.append({'threshold':threshold,'validation_utility':result['average_reward']})
    best=max(candidates,key=lambda r:r['validation_utility'])
    write(folder/'rule_selection.json',{'selection':'maximum natural validation utility','candidates':candidates,'selected':best})
    path=folder/'expected_dp.joblib'
    if not path.exists():
        pool=indices_for(source,'policy_train');selected=np.random.default_rng(42).choice(pool,min(500,len(pool)),replace=False)
        joblib.dump(fit_expected(source,selected),path)
    expected=FittedPolicy(joblib.load(path))
    return choices+[('B08_Rule',RulePolicy(best['threshold'])),('B09_Greedy',greedy),('B10_Supervised',supervised),('R01_ExpectedDP',expected)]
