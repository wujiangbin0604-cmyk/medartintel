"""Current-session CPU queue: two bounded subprocesses, persisted job states."""
import argparse
import json
import subprocess
import time
import uuid
from pathlib import Path
from datetime import datetime,timezone

ROOT=Path(__file__).resolve().parents[1];TASKS=ROOT/'experiments/rl_agent';PYTHON=ROOT/'.venv/Scripts/python.exe'
def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp');tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    for _ in range(100):
        try:tmp.replace(path);return
        except PermissionError:time.sleep(.02)
    raise PermissionError(str(path))


def plan():
    jobs={}
    def add(identifier,kind,phase,protocol,**extra):jobs[identifier]={'experiment_id':identifier,'kind':kind,'phase':phase,'protocol':protocol,**extra}
    ablations=['A01_without_RR','A02_without_disagreement','A03_without_quality','A04_without_morphology','A05_without_cost','A06_without_abstention','A07_without_calibration_features','A08_without_budget_feature','A09_without_availability_features','A11_single_classifier','A12_without_balanced_training']
    sensitivity=[f'alpha_{v}' for v in (1.,2.,3.,5.)]+[f'beta_{v}' for v in (.1,.3,.5,.8)]+[f'lambda_{v}' for v in (0.,.25,.5,1.,2.)]+['sampling_'+s for s in ('natural','class','patient','patient_class')]+['class_balanced_reward']+['cost_'+s for s in ('uniform','measured','hybrid')]
    for p in ('nsv','nsvf'):
        for fold in range(5):
            for name in ablations:add(f'ablation_{p}_fold{fold}_{name}_seed42','ablation',1,p,outer_fold=fold,seed=42,variant=name)
            for name in sensitivity:add(f'sensitivity_{p}_fold{fold}_{name}_seed42','sensitivity',1,p,outer_fold=fold,seed=42,variant=name,steps=25000)
            for seed in (42,123,2026,3407,9527):
                add(f'risk_{p}_fold{fold}_q50_cvar_tau0.2_seed{seed}','risk',1,p,outer_fold=fold,seed=seed,quantiles=50,risk='cvar',tau=.2)
                add(f'reward_confirm_{p}_fold{fold}_seed{seed}','reward_confirmation',2,p,outer_fold=fold,seed=seed)
        for quantiles in (50,100,200):add(f'risk_{p}_fold0_q{quantiles}_mean_tau1.0_seed42','risk',1,p,outer_fold=0,seed=42,quantiles=quantiles,risk='mean',tau=1.)
        for risk in ('quantile','cvar'):
            for tau in (.1,.2,.5,1.):add(f'risk_{p}_fold0_q50_{risk}_tau{tau}_seed42','risk',1,p,outer_fold=0,seed=42,quantiles=50,risk=risk,tau=tau)
        for group in ('T03','T04','T05'):
            for cap in (10,50,200):
                for steps in (2000,10000,25000):add(f'external_{p}_{group}_labels{cap}_steps{steps}','external',1,p,group=group,label_cap=cap,steps=steps,seed=42,dataset='INCART')
        for group in ('random_cost_visible','random_cost_blind','target_finetuned','target_scratch'):
            for seed in (42,123,2026):add(f'cost_{p}_{group}_seed{seed}','cost',2 if group.startswith('target') else 1,p,group=group,seed=seed,dataset='INCART' if group.startswith('target') else 'MIT-BIH')
        for kind in ('evaluate_ablation','evaluate_rewards','evaluate_risk','evaluate_external','evaluate_cost','robustness'):
            add(f'{kind}_{p}',kind,3,p)
        add(f'knowledge_{p}','knowledge',4,p)
    add('llm_fixed_tasks_real_provider','llm',3,'nsvf')
    value={'version':'round2-extended-v2.1','created':datetime.now(timezone.utc).isoformat(),'jobs':list(jobs.values()),
        'resources':{'workers':2,'torch_threads_per_worker':2,'knowledge_workers':1},
        'selection':'local 25k sensitivity screens in every outer fold; alpha/beta/lambda chosen only with that fold validation; independent confirmation uses locally locked budget',
        'stability':'RR h2 AUROC>=.60 and increment>=.02 in3/5 seeds and3/5 folds before confirmatory direction interpretation',
        'primary_gate':'primary_pipeline Completed and independent row verification before extended studies'}
    write(TASKS/'extended_manifest.json',value)
    for job in jobs.values():
        path=TASKS/'tasks'/f"{job['experiment_id']}.json"
        if not path.exists():write(path,{**job,'stage':job['kind'],'status':'Planned'})
    return value


def run_queue(jobs,workers):
    pending=[]
    for job in jobs:
        state=TASKS/'queue'/f"{job['experiment_id']}.json"
        if state.exists() and read(state).get('status')=='Completed':continue
        pending.append(job)
    active={};failed=[]
    while pending or active:
        while pending and len(active)<workers:
            job=pending.pop(0);identifier=job['experiment_id'];log=TASKS/'logs'/f'{identifier}.log';handle=log.open('a',encoding='utf-8')
            process=subprocess.Popen([str(PYTHON),'-B','-m','src.rl_agent.experiments.run_registered_study',identifier],cwd=ROOT,stdout=handle,stderr=subprocess.STDOUT)
            active[process.pid]=(process,job,handle);write(TASKS/'queue'/f'{identifier}.json',{'status':'Running','pid':process.pid,'started':datetime.now(timezone.utc).isoformat()});print('Running',identifier,flush=True)
        for pid,(process,job,handle) in list(active.items()):
            result=process.poll()
            if result is None:continue
            handle.close();identifier=job['experiment_id'];status='Completed' if result==0 else 'Failed'
            write(TASKS/'queue'/f'{identifier}.json',{'status':status,'exit_code':result,'ended':datetime.now(timezone.utc).isoformat()})
            print(status,identifier,flush=True)
            if result:failed.append(identifier)
            del active[pid]
        if active:time.sleep(5)
    if failed:raise RuntimeError('Failed studies: '+', '.join(failed))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan-only',action='store_true');args=parser.parse_args()
    manifest=plan()
    if args.plan_only:print('Registered',len(manifest['jobs']),'extended tasks');return
    started=time.monotonic()
    while True:
        path=TASKS/'primary_pipeline.json'
        if path.exists() and read(path).get('status')=='Completed':break
        if time.monotonic()-started>43200:raise TimeoutError('Main study gate not completed; inspect primary supervisor logs')
        time.sleep(10)
    for phase in (1,2,3,4):run_queue([j for j in manifest['jobs'] if j['phase']==phase],1 if phase==4 else 2)
    write(TASKS/'extended_pipeline.json',{'status':'Completed','tasks':len(manifest['jobs']),'ended':datetime.now(timezone.utc).isoformat()})


if __name__=='__main__':main()
