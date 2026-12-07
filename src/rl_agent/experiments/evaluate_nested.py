"""Natural full-outer evaluation after validation-selected checkpoints are frozen."""
import argparse
from datetime import datetime,timezone
import platform
import gzip
import json
import torch
import numpy as np
from scipy.stats import beta
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..data.patient_split import indices_for
from ..policies.dqn import NeuralPolicy
from ..training.evaluation import metrics
from ..envs.reward import RewardConfig
from .run_nested_cv import source_for,SEEDS,ALGORITHMS,update_status,task
from .run_baselines import methods
from .batch_evaluation import evaluate_batch


def read_predictions(folder,filename='predictions.json'):
    path=folder/filename
    if path.exists():return read(path)
    with gzip.open(str(path)+'.gz','rt',encoding='utf-8') as handle:return json.load(handle)


def save_predictions(path,rows):
    path.parent.mkdir(parents=True,exist_ok=True)
    with gzip.open(str(path)+'.gz','wt',encoding='utf-8',compresslevel=6) as handle:json.dump(rows,handle,ensure_ascii=False,allow_nan=False,separators=(',',':'))


def selective_rows(rows,threshold,reward=None):
    reward=reward or RewardConfig()
    result=[]
    for row in rows:
        accepted=row['probabilities'] is not None and max(row['probabilities'])>=threshold
        result.append({**row,'accepted':accepted,
            'reward':reward.terminal(row['prediction'],row['label'],accepted)-reward.cost_lambda*row['cost']})
    return result


def operating_points(calibration,outer,classes,reward=None):
    confidence=np.array([max(r['probabilities']) for r in calibration])
    errors=np.array([r['prediction']!=r['label'] for r in calibration])
    points=[]
    for coverage in (.5,.7,.9,1.):
        threshold=float(np.quantile(confidence,1-coverage)) if coverage<1 else 0.
        m=metrics(selective_rows(outer,threshold,reward),classes)
        points.append({'type':'fixed_calibration_coverage','target':coverage,'threshold':threshold,'metrics':m})
        points[-1]['calibration_achieved_coverage']=float(np.mean(confidence>=threshold))
        points[-1]['scope']='posthoc threshold on forced acquisition; confidence ties and patient shift can change achieved coverage; acquisition cost is retained'
    thresholds=np.unique(np.quantile(confidence,np.linspace(0,1,51)))
    for risk in (.05,.1,.2):
        feasible=[]
        for threshold in thresholds:
            accepted=confidence>=threshold;n=int(accepted.sum());wrong=int(errors[accepted].sum())
            upper=float(beta.ppf(1-.05/len(thresholds),wrong+1,n-wrong)) if wrong<n else 1.
            if upper<=risk:feasible.append((n,float(threshold),upper))
        if feasible:
            n,threshold,upper=max(feasible)
            m=metrics(selective_rows(outer,threshold,reward),classes)
            points.append({'type':'calibration_risk_bound','target':risk,'threshold':threshold,'calibration_upper':upper,'metrics':m,
                           'scope':'Bonferroni-adjusted binomial screening over calibration cutoffs; IID-beat assumption is not guaranteed for clustered patients; no unseen-patient medical risk guarantee'})
        else:points.append({'type':'calibration_risk_bound','target':risk,'status':'NoFeasibleCalibrationThreshold'})
    return points


def evaluate_method(source,policy,folder,protocol,fold,name,seed,env_config=None,reward=None,complete_trajectories=False):
    if (folder/'metrics.json').exists():
        saved=read(folder/'metrics.json')
        if saved['cache_sha256']!=source.manifest['cache_sha256'] or saved.get('env_config',{})!=(env_config or {}):raise ValueError('Evaluation provenance changed')
        if not complete_trajectories or (folder/'trajectories/manifest.json').exists():return saved
    started=datetime.now(timezone.utc).isoformat()
    outer=indices_for(source,'outer_evaluation');cal=indices_for(source,'calibration')
    native,rows=evaluate_batch(policy,source,outer,env_config=env_config,reward=reward,
        trace_folder=folder/'trajectories' if complete_trajectories else None)
    forced,forced_rows=evaluate_batch(policy,source,outer,force_classification=True,env_config=env_config,reward=reward)
    _,calibration=evaluate_batch(policy,source,cal,force_classification=True,env_config=env_config,reward=reward)
    points=operating_points(calibration,forced_rows,source.manifest['classes'],reward)
    support=native['coverage_by_class'].get('F',{})
    f=native['per_class'].get('F',{})
    value={'status':'Completed','protocol':protocol,'method':name,'outer_fold':fold,'seed':seed,
        'dataset':source.manifest.get('dataset','MIT-BIH'),
        'patient_count':len(set(source.groups[outer])),'sample_count':len(outer),'F_support':support.get('n',0),
        'macro_f1':native['macro_f1'],'balanced_accuracy':native['balanced_accuracy'],
        'forced_macro_f1':forced['macro_f1'],'forced_balanced_accuracy':forced['balanced_accuracy'],'forced_accuracy':forced['accuracy'],
        'correct_acceptance':native['correct_acceptance'],'incorrect_acceptance':native['incorrect_acceptance'],
        'F_recall_accepted':f.get('recall'),'F_coverage':support.get('accepted',0)/support['n'] if support.get('n',0)>0 else None,
        'F_recall_all':sum(r['accepted'] and r['prediction']==3 and r['label']==3 for r in rows)/support['n'] if support.get('n',0)>0 else None,
        'F_recall_forced':forced['per_class'].get('F',{}).get('recall'),
        'coverage':native['coverage'],'selective_risk':native['selective_risk'],'aurc':forced['aurc_accepted'],
        'ece':forced['ece_accepted'],'brier':forced['brier_accepted'],'average_tool_calls':native['average_tool_calls'],
        'average_tool_cost':native['average_cost'],'mean_reward':native['average_reward'],
        'latency':native['average_latency_ms'],'native':native,'forced':forced,'operating_points':points,
        'cache_sha256':source.manifest['cache_sha256'],'split_sha256':source.manifest['split_sha256'],
        'model_hashes':source.manifest['checkpoint_hashes'],
        'policy_checkpoint_sha256':getattr(policy,'checkpoint_sha256',None),
        'checkpoint_step':getattr(policy,'checkpoint_step',None),'training_risk':getattr(policy,'training_risk',None),
        'training_tau':getattr(policy,'training_tau',None),
        'policy_risk':getattr(policy,'risk',None),'policy_tau':getattr(policy,'tau',None),
        'started':started,'ended':datetime.now(timezone.utc).isoformat(),'python':platform.python_version(),'torch':str(torch.__version__),
        'evaluation_source_sha256':sha256(ROOT/'src/rl_agent/experiments/batch_evaluation.py'),
        'prediction_files':{'native':'predictions.json.gz','forced':'forced_predictions.json.gz'},
        'confidence_protocol':'complete cohort rerun with ABSTAIN masked; acquisition path may change; max acquired-ensemble probability; stable descending order; AURC mean cumulative error',
        'env_config':env_config or {},'reward':vars(reward) if reward else None}
    save_predictions(folder/'predictions.json',rows);save_predictions(folder/'forced_predictions.json',forced_rows);write(folder/'metrics.json',value)
    return value



def evaluate_fold(protocol,fold):
    source=source_for(protocol,fold);root=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}'
    selected=methods(source,root/'baselines')
    for algorithm in ALGORITHMS:
        for seed in SEEDS:
            checkpoint=root/'runs'/f'{algorithm}_seed{seed}/best.pt'
            if sha256(checkpoint)!=read(checkpoint.parent/'result.json')['checkpoint_sha256']:raise ValueError('Policy checkpoint changed')
            policy=NeuralPolicy.load(checkpoint);selected.append((f'M_{algorithm}_seed{seed}',policy))
            if algorithm=='qr_dqn':
                risk=NeuralPolicy.load(checkpoint);risk.risk='cvar';risk.tau=.2;selected.append((f'M_cvar_qr_dqn_seed{seed}',risk))
    for name,policy in selected:
        seed=int(name.split('_seed')[-1]) if '_seed' in name else 42
        method=name.split('_seed')[0]
        result=evaluate_method(source,policy,root/'evaluation'/name,protocol,fold,method,seed,complete_trajectories=name.startswith('M_'))
        print(protocol,fold,name,result['macro_f1'],result['coverage'],flush=True)
    from .counterfactual import oracle_batch_rows
    oracle_path=root/'evaluation/R02_FullInformationOracle/predictions.json'
    if not oracle_path.exists():
        rows=oracle_batch_rows(source,indices_for(source,'outer_evaluation'));write(oracle_path,rows)
        write(oracle_path.parent/'summary.json',{'status':'Completed','scope':'label-aware complete case information, evaluation-only upper reference',
            'mean_reward':float(np.mean([r['oracle_return'] for r in rows])),'patients':len(set(r['patient_group'] for r in rows)),
            'samples':len(rows),'cache_sha256':source.manifest['cache_sha256']})
    return {'methods':len(selected),'cache_sha256':source.manifest['cache_sha256']} 

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--protocol',choices=['nsv','nsvf','both'],default='both');args=parser.parse_args()
    for protocol in (['nsv','nsvf'] if args.protocol=='both' else [args.protocol]):
        # Evaluation waits for every prespecified main run, preventing outer-driven selection.
        for fold in range(5):
            for algorithm in ALGORITHMS:
                for seed in SEEDS:
                    result=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/f'{algorithm}_seed{seed}/result.json'
                    if not result.exists() or read(result)['status']!='Completed':raise RuntimeError('Freeze all main runs before outer evaluation')
        for fold in range(5):
            task(f'outer_evaluation_{protocol}_fold{fold}',{'stage':'outer_evaluation','protocol':protocol,'outer_fold':fold},lambda protocol=protocol,fold=fold:evaluate_fold(protocol,fold))
    from .aggregate_results import main as aggregate
    aggregate();update_status()


if __name__=='__main__':main()
