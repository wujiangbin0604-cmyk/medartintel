"""Recoverable per-task nested research runner; evaluation follows locked selection."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import platform
import traceback
import numpy as np
import torch
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..data.evidence_cache import EvidenceCache
from ..training.train import train
from .build_nested_cache import build

SEEDS=[42,123,2026,3407,9527]
ALGORITHMS=['dqn','double_dqn','qr_dqn']
TASKS=ROOT/'experiments/rl_agent'


def now():return datetime.now(timezone.utc).isoformat()


def update_status():
    files=sorted((TASKS/'tasks').glob('*.json'))
    tasks=[read(p) for p in files]
    write(TASKS/'status.json',{'updated':now(),'counts':{s:sum(t['status']==s for t in tasks) for s in ['Planned','Running','Completed','Failed']},'tasks':tasks})


def task(task_id,metadata,work):
    path=TASKS/'tasks'/f'{task_id}.json'
    if path.exists() and read(path)['status']=='Completed':return read(path).get('result')
    item={'experiment_id':task_id,**metadata,'status':'Running','started':now(),'python':platform.python_version(),'torch':str(torch.__version__)}
    write(path,item);update_status()
    try:
        result=work();item.update(status='Completed',ended=now(),result=result);write(path,item);return result
    except Exception as exc:
        item.update(status='Failed',ended=now(),error=f'{type(exc).__name__}: {exc}')
        write(path,item);(TASKS/'logs'/f'{task_id}.error.txt').write_text(traceback.format_exc(),encoding='utf-8');raise
    finally:update_status()


def config():
    return {'env_config':{'sampling':'patient_class'},'validation_sampling':'class_stratified',
            'selection_metric':'class_mean_utility','validation_interval':5000,'validation_backend':'batch'}


def source_for(protocol,fold):return EvidenceCache.load(ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/cache')


def initialize():
    jobs=[]
    for protocol in ('nsv','nsvf'):
        for fold in range(5):
            jobs.append({'experiment_id':f'cache_{protocol}_fold{fold}','protocol':protocol,'outer_fold':fold,'stage':'cache','status':'Planned'})
            for algorithm in ALGORITHMS:
                for seed in SEEDS:
                    jobs.append({'experiment_id':f'train_{protocol}_fold{fold}_{algorithm}_seed{seed}',
                       'protocol':protocol,'outer_fold':fold,'algorithm':algorithm,'seed':seed,'stage':'train','status':'Planned'})
    manifest={'version':'round2-nested-v2','created':now(),'jobs':jobs,'resources':{'logical_cpu':__import__('os').cpu_count(),'cuda':torch.cuda.is_available(),'max_concurrent_base_processes':2,'torch_threads_per_process':2},
       'training':config(),'budget_candidates':[25000,50000,100000,250000,500000],
       'budget_rule':'Evaluate 25k/50k on fold0 development only. Choose25k if best class-mean validation utility gain at50k<=.02; otherwise evaluate100k, choose50k if gain100k<=.02 else100k. Larger budgets deferred unless development slope justifies a new protocol.',
       'evaluation':'all natural outer beats, native acceptance and separately forced classification; no outer tuning',
       'source_hashes':{str(p.relative_to(ROOT).as_posix()):sha256(p) for p in (ROOT/'src/rl_agent').rglob('*.py')}}
    path=TASKS/'manifest.json'
    if not path.exists():write(path,manifest)
    for job in jobs:
        target=TASKS/'tasks'/f"{job['experiment_id']}.json"
        if not target.exists():write(target,job)
    update_status()


def run_cache(protocol,fold):
    def work():
        source=build(protocol,fold)
        return {'cache_sha256':source.manifest['cache_sha256'],'result_path':str((ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/cache/manifest.json').relative_to(ROOT))}
    return task(f'cache_{protocol}_fold{fold}',{'protocol':protocol,'outer_fold':fold,'stage':'cache'},work)


def budget_path(protocol,fold):return ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/budget_selection.json'


def selected_steps(protocol,fold):return read(budget_path(protocol,fold))['selected_steps']


def pilot(protocol,fold=0):
    source=source_for(protocol,fold);scores=[]
    selection=budget_path(protocol,fold)
    if selection.exists():return read(selection)['selected_steps']
    if fold==0:
        previous=ARTIFACTS/'nested_v2'/protocol/'budget_selection.json'
        if previous.exists():
            value=read(previous);value['selection_scope']='only this outer fold validation patients; no other outer fold budget inherited'
            value['validation_patients']=source.manifest['protocol']['partitions']['policy_validation']
            value['excluded_outer_patients']=source.manifest['protocol']['partitions']['outer_evaluation']
            value['version']='per-outer-budget-v2.1';write(selection,value);return value['selected_steps']
    for steps in (25000,50000,100000):
        folder=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/pilot'/f'dqn_seed42_{steps}'
        existing=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs/dqn_seed42'
        if (existing/'result.json').exists() and read(existing/'result.json').get('status')=='Completed':
            provenance=read(existing/'protocol.json')
            if provenance['steps']==steps and provenance['cache_sha256']==source.manifest['cache_sha256'] and all(provenance['config'].get(k)==v for k,v in config().items()):folder=existing
        if not (folder/'result.json').exists():train(source,folder,'dqn',steps,42,config=config())
        result=read(folder/'result.json');scores.append({'steps':steps,'score':result['best_validation_utility'],'checkpoint_sha256':result['checkpoint_sha256'],
            'result_path':str(folder.relative_to(ROOT))})
        if len(scores)>1 and scores[-1]['score']-scores[-2]['score']<=.02:
            selected=scores[-2]['steps'];break
    else:selected=100000
    write(selection,{'status':'Completed','version':'per-outer-budget-v2.1','selected_steps':selected,'development_fold':fold,'algorithm':'dqn','seed':42,'candidates':scores,
                     'selection_scope':'only this outer fold validation patients; outer results unopened','config':config(),
                     'validation_patients':source.manifest['protocol']['partitions']['policy_validation'],
                     'excluded_outer_patients':source.manifest['protocol']['partitions']['outer_evaluation']})
    return selected


def run_train(protocol,fold,algorithm,seed,steps):
    source=source_for(protocol,fold);folder=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/f'{algorithm}_seed{seed}'
    def work():
        if (folder/'result.json').exists() and read(folder/'result.json')['status']=='Completed':return read(folder/'result.json')
        return train(source,folder,algorithm,steps,seed,config=config(),resume=(folder/'resume.pt').exists())
    return task(f'train_{protocol}_fold{fold}_{algorithm}_seed{seed}',{'stage':'train','protocol':protocol,'outer_fold':fold,'algorithm':algorithm,'seed':seed,
           'budget_selection_sha256':sha256(budget_path(protocol,fold)),'budget_protocol':'per-outer-budget-v2.1',
           'steps':steps,'split_sha256':source.manifest['split_sha256'],'cache_sha256':source.manifest['cache_sha256'],
           'training_source_sha256':sha256(ROOT/'src/rl_agent/training/train.py'),
           'model_hashes':source.manifest['checkpoint_hashes'],'reward':{'correct':1,'incorrect':2,'abstention':.3,'cost_lambda':1},
           'config':config(),'result_path':str(folder.relative_to(ROOT))},work)


def main():
    p=argparse.ArgumentParser();p.add_argument('--protocol',choices=['nsv','nsvf','both'],default='both');p.add_argument('--stage',choices=['init','cache','pilot','train','all'],default='init')
    p.add_argument('--folds',nargs='+',type=int,default=list(range(5)));p.add_argument('--algorithms',nargs='+',default=ALGORITHMS);p.add_argument('--seeds',nargs='+',type=int,default=SEEDS);args=p.parse_args()
    initialize()
    if args.stage=='init':return
    smoke=read(ARTIFACTS/'nested_smoke_v2/smoke_results.json')
    if smoke['status']!='Completed':raise RuntimeError('Complete multi-fold smoke first')
    for protocol in (['nsv','nsvf'] if args.protocol=='both' else [args.protocol]):
        if args.stage in ('cache','all'):
            for fold in args.folds:run_cache(protocol,fold)
        if args.stage in ('pilot','all'):
            for fold in args.folds:pilot(protocol,fold)
        if args.stage in ('train','all'):
            for fold in args.folds:
                steps=selected_steps(protocol,fold)
                for algorithm in args.algorithms:
                    for seed in args.seeds:run_train(protocol,fold,algorithm,seed,steps)


if __name__=='__main__':main()
