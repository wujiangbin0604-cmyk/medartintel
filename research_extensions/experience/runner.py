from __future__ import annotations
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
import time
import numpy as np
import pandas as pd
import torch
from .common import BASE, ROOT, read, save, journal, jsonl, provenance, digest
from .data import prepare, load_rows
from .environment import ACTIONS, Reward, rollout, vector
from .policies import DQN, Policy
from .memory import Memory
from .discovery import discover, shuffled
from .verification import validate, statistical_candidates
from .statistics import metrics, paired_patient_test


def emit(output,kind,**values):
    event={'kind':kind,**values}; journal(output/'events.jsonl',event)
    print(json.dumps(event,ensure_ascii=False),flush=True)


def train_policy(output,name,rows,seed,episodes,memory=None):
    path=output/f'{name}_{seed}.pt'
    policy=DQN(seed)
    if path.exists():
        policy.network.load_state_dict(torch.load(path,weights_only=True))
    else:
        policy.train(rows,episodes,path,memory)
    return policy


def sources(output,rows,cfg):
    traces=[]; source={}; targets={}
    for seed in cfg['seeds']:
        emit(output,'source_training',seed=seed)
        source[seed]=train_policy(output,'source',rows['fit'],seed,cfg['source_episodes'])
        targets[seed]=train_policy(output,'target',rows['discovery'],seed+10000,cfg['target_episodes'])
        file=output/f'trajectories_{seed}.jsonl'
        if file.exists():
            traces.extend(jsonl(file)); continue
        policies=[('random',Policy('random',seed)),('fixed',Policy('fixed',seed)),('greedy',Policy('greedy',seed)),('late',source[seed])]
        for stage,ep in [('early',max(1,cfg['source_episodes']//5)),('middle',max(1,cfg['source_episodes']//2))]:
            policy=DQN(seed); policy.network.load_state_dict(torch.load(output/f'source_{seed}_stage{ep}.pt',weights_only=True))
            policies.append((stage,policy))
        for stage,policy in policies:
            for row in rows['discovery']:
                trace=rollout(row,policy,seed,stage)
                journal(file,trace); traces.append(trace)
        emit(output,'source_complete',seed=seed,trajectories=len(jsonl(file)))
    summary=pd.DataFrame([{k:v for k,v in t.items() if k not in ['initial_state','state_transitions','model_predictions','confidence_scores','available_features','actions','matched_experiences']} for t in traces])
    summary.to_csv(output/'trajectories.csv',index=False)
    try:
        pd.DataFrame({'trajectory_json':[json.dumps(t,ensure_ascii=False) for t in traces]}).to_parquet(output/'trajectories.parquet',index=False)
        save(output/'export_status.json',{'jsonl':True,'csv':True,'parquet':True})
    except ImportError:
        save(output/'export_status.json',{'jsonl':True,'csv':True,'parquet':False,'reason':'Install pyarrow to enable Parquet export.'})
    return traces,source,targets


class RawMemory(Memory):
    """G3: nearest observed state/action; labels and outcome columns are discarded."""
    def __init__(self,traces,budget):
        super().__init__()
        pairs=[(vector(s['state']),s['action']) for t in traces for s in t['state_transitions']][:budget]
        self.x=np.stack([x for x,_ in pairs]) if pairs else np.empty((0,23))
        self.actions=[a for _,a in pairs]

    def recommend(self,state,mask):
        if not len(self.x): return None
        order=np.argsort(np.sum((self.x-vector(state))**2,axis=1))
        for i in order:
            a=self.actions[i]
            if mask[ACTIONS.index(a)]: return {'experience_id':'raw-nearest-state','recommended_action':a}
        return None


def discovery_phase(output,traces,cfg):
    rng=np.random.default_rng(cfg['split_seed'])
    rl=[t for t in traces if t['source_policy']=='dqn' and t['training_stage']=='late']
    random=[t for t in traces if t['source_policy']=='random']
    budget=min(cfg['llm_trajectory_budget'],len(rl),len(random))
    def sample(items):
        return [items[int(i)] for i in rng.choice(len(items),budget,replace=False)]
    rl_sample,random_sample=sample(rl),sample(random)
    save(output/'source_sampling.json',{'equal_trajectory_budget':budget,'random_unique_beats':len({t['beat_id'] for t in random_sample}),
                                      'rl_unique_beats':len({t['beat_id'] for t in rl_sample}),
                                      'random_actions':{a:sum(a in t['actions'] for t in random_sample) for a in ACTIONS},
                                      'rl_actions':{a:sum(a in t['actions'] for t in rl_sample) for a in ACTIONS},
                                      'shuffle':'within-policy and training-stage outcome-bundle permutation; state/action marginals preserved'})
    groups={'G4':[],'G5':shuffled(rl_sample,cfg['split_seed']),'G7':random_sample,'G8':rl_sample}
    candidates={'G6':statistical_candidates(rl_sample,cfg['max_candidates'])}
    for group,data in groups.items():
        emit(output,'discovery_started',group=group,trajectories=len(data))
        try:
            candidates[group]=discover(data,output/'discovery'/group,group,cfg['llm_rounds'])
        except RuntimeError as exc:
            emit(output,'discovery_failed',group=group,error=str(exc))
            candidates[group]=read(output/'discovery'/group/'candidates.json',[])
        emit(output,'discovery_finished',group=group,candidates=len(candidates[group]))
    candidates['G9']=deepcopy(candidates['G8'])
    save(output/'candidates.json',candidates)
    return candidates


def evaluate(output,rows,targets,knowledge,traces,cfg):
    identity={'config_sha256':digest(output/'config.json'),'knowledge_sha256':digest(output/'knowledge_groups.json'),
              'targets':{str(s):digest(output/f'target_{s+10000}.pt') for s in cfg['seeds']}}
    lock=read(output/'evaluation_lock.json')
    if lock:
        if lock['identity']!=identity: raise ValueError('Evaluation was locked under different inputs; no post-hoc replacement permitted')
        if (output/'evaluation.json').exists(): return read(output/'evaluation.json')
    else:
        save(output/'evaluation_lock.json',{'identity':identity,'time_unix':time.time(),'role':'prespecified development holdout, not virgin final test'})
    result=[]; all_traces={}
    groups=['G0','G1','G2','G3','G4','G5','G6','G7','G8','G9']
    raw=RawMemory([t for t in traces if t['source_policy']=='dqn' and t['training_stage']=='late'],cfg['llm_trajectory_budget'])
    for group in groups:
        if group in ['G4','G5','G7','G8','G9'] and not knowledge.get(group):
            result.append({'group':group,'status':'not_available','reason':'No actual LLM candidates available; never substituted with mock/statistical rules'})
            continue
        variants=['zero_shot','few_shot'] if group not in ['G0','G1'] else ['zero_shot']
        for mode in variants:
            key=f'{group}:{mode}'; collected=[]
            for seed in cfg['seeds']:
                policy=deepcopy(targets[seed]); policy.rng=np.random.default_rng(seed+50000)
                memory=raw if group=='G3' else Memory(knowledge.get(group,[]),allow_unvalidated=group=='G9') if group not in ['G0','G1','G2'] else None
                if group in ['G0','G1']: policy=Policy('all' if group=='G0' else 'fixed',seed)
                if mode=='few_shot':
                    checkpoint=output/f'{group}_few_{seed}.pt'
                    if checkpoint.exists(): policy.network.load_state_dict(torch.load(checkpoint,weights_only=True))
                    else: policy.train(rows['discovery'],cfg['fewshot_episodes'],checkpoint,memory)
                for row in rows['evaluation']:
                    t=rollout(row,policy,seed,mode,memory)
                    t['group']=group; t['mode']=mode
                    collected.append(t)
            all_traces[key]=collected
            with (output/f'evaluation_{group}_{mode}.jsonl').open('w',encoding='utf-8') as f:
                for t in collected: f.write(json.dumps(t,ensure_ascii=False)+'\n')
            per_seed=[{'seed':s,**metrics([t for t in collected if t['seed']==s])} for s in cfg['seeds']]
            row={'group':group,'mode':mode,'status':'completed','metrics':metrics(collected),'per_seed':per_seed,
                 'active_experiences':len(memory.experiences) if memory and group!='G3' else None}
            baseline=all_traces.get(f'G2:{mode}')
            if baseline and group!='G2': row['paired_vs_G2']=paired_patient_test(baseline,collected,cfg['bootstrap'],cfg['split_seed'])
            result.append(row); emit(output,'evaluation_group',group=group,mode=mode,macro_f1=row['metrics']['macro_f1'])
    save(output/'evaluation.json',result)
    return result


def interventions(output,rows,targets,knowledge,cfg):
    if (output/'ablation.json').exists(): return
    experiences=knowledge.get('G8',[])
    active=Memory(experiences).experiences
    variants={'off':Memory([]),'on':Memory(active)}
    shuffled_actions=deepcopy(active)
    rng=np.random.default_rng(cfg['split_seed'])
    for e in shuffled_actions: e['recommended_action']=str(rng.choice(ACTIONS))
    variants['random_action']=Memory(shuffled_actions)
    for e in active: variants['delete_'+e['experience_id']]=Memory(active,disabled=[e['experience_id']])
    result=[]
    for name,memory in variants.items():
        ts=[rollout(r,deepcopy(p),s,'ablation',memory) for s,p in targets.items() for r in rows['evaluation']]
        result.append({'variant':name,'active_experiences':len(memory.experiences),'metrics':metrics(ts),
                       'interpretation':'No matched active experience; mechanism is inert.' if not active else 'fixed frozen policy intervention'})
    save(output/'ablation.json',result)


def transfer(output,rows,targets,knowledge,cfg):
    if (output/'transfer.json').exists(): return
    result=[]
    # Noise perturbs the waveform and all perception probabilities are recomputed from fresh model artifacts.
    import joblib
    from src.models.classifiers import HeartbeatCNN
    bundle=joblib.load(output/'perception.joblib'); calibrators=joblib.load(output/'calibrators.joblib')
    cnn=HeartbeatCNN(2); cnn.load_state_dict(torch.load(output/'cnn.pt',weights_only=True)); cnn.eval()
    original=np.stack([r['waveform'] for r in rows['evaluation']])
    for noise in [0.,.05,.15]:
        rng=np.random.default_rng(cfg['split_seed'])
        x=original+rng.normal(size=original.shape)*noise*np.std(original,axis=1,keepdims=True)
        xn=((x-bundle['wave_mean'])/bundle['wave_std']).astype(np.float32)
        with torch.inference_mode(): pc=torch.softmax(cnn(torch.from_numpy(xn[:,None,:])),1).numpy()
        raw=[bundle['lr'].predict_proba(bundle['scaler'].transform(xn)),bundle['rf'].predict_proba(xn),pc]
        for j in range(3):
            p=np.clip(raw[j][:,1],1e-6,1-1e-6)
            raw[j]=calibrators[j].predict_proba(np.log(p/(1-p))[:,None])
        noised=[]
        for i,row in enumerate(rows['evaluation']):
            r=deepcopy(row); r['probabilities']=np.stack([p[i] for p in raw]); r['quality']=float(1/(1+np.std(np.diff(xn[i]))))
            r['morphology']=np.array([np.ptp(xn[i]),np.std(xn[i]),np.mean(np.abs(np.diff(xn[i])))])
            noised.append(r)
        for group in ['G2','G6','G8']:
            if group=='G8' and not knowledge.get('G8'): continue
            for target_name in ['dqn','greedy']:
                ts=[]
                for seed,p in targets.items():
                    policy=deepcopy(p) if target_name=='dqn' else Policy('greedy',seed)
                    ts.extend(rollout(r,policy,seed,'transfer',Memory(knowledge.get(group,[]))) for r in noised)
                result.append({'group':group,'policy':target_name,'noise_relative_std':noise,'metrics':metrics(ts),
                               'patients':{p:metrics([t for t in ts if t['patient_id']==p]) for p in sorted({t['patient_id'] for t in ts})}})
    save(output/'transfer.json',result)


def economics(output,cfg):
    evaluation=read(output/'evaluation.json',[])
    rows=[r for r in evaluation if r['status']=='completed' and r['mode']=='zero_shot']
    baseline=next((r for r in rows if r['group']=='G2'),None)
    extraction=[read(output/'discovery'/g/'status.json',{}) for g in ['G4','G5','G7','G8']]
    source_seconds=sum(read(output/f'source_{s}.json',{}).get('wall_seconds',0) for s in cfg['seeds'])
    validation_seconds=sum(read(output/'validation'/g/'validation.json',{}).get('wall_seconds',0) for g in ['G4','G5','G6','G7','G8'])
    result={'measured_source_training_wall_seconds':source_seconds,'measured_validation_wall_seconds':validation_seconds,
            'perception':read(output/'perception.json'), 'llm_usage':[s for s in extraction if s],
            'currency_total':None,'currency_status':'No CPU/GPU/storage tariff supplied; provider prices not assumed.',
            'storage_bytes':sum(p.stat().st_size for p in output.rglob('*') if p.is_file()),
            'compression_bytes':{'full_trajectories':sum(p.stat().st_size for p in output.glob('trajectories_*.jsonl')),
                                 'sampled_trajectories':len(json.dumps(jsonl(output/f"trajectories_{cfg['seeds'][0]}.jsonl")[:cfg['llm_trajectory_budget']]).encode()),
                                 'knowledge':(output/'knowledge_groups.json').stat().st_size if (output/'knowledge_groups.json').exists() else 0},
            'methods':rows,'reuse_counts':[1,5,10,50,100],'reuse_estimates':[],
            'cost_units':'simulated tool/review units; measured wall seconds separately; no conversion between them'}
    if baseline:
        for row in rows:
            if row['group']=='G2': continue
            comparison=row.get('paired_vs_G2',{})
            noninferior=bool(comparison and comparison['accuracy']['ci95'][0]>=-cfg['accuracy_margin'] and comparison['abnormal_recall']['ci95'][0] is not None and comparison['abnormal_recall']['ci95'][0]>=-cfg['recall_margin'])
            result['reuse_estimates'].append({'group':row['group'],'simulated_inference_saving_rate':1-row['metrics']['decision_cost']/baseline['metrics']['decision_cost'] if baseline['metrics']['decision_cost'] else None,
                                              'noninferiority_passed':noninferior,'positive_economic_claim':False,
                                              'break_even_agents':None,'reason':'Full monetary tariffs missing; simulator cost alone cannot prove total economic value.'})
    save(output/'economics.json',result)
    return result


def run(profile,output,command='full'):
    output=Path(output).resolve()
    if output.is_relative_to((ROOT/'results/experience/standard').resolve()):
        raise ValueError('The released standard study is read-only. Choose a new output directory.')
    output.mkdir(parents=True,exist_ok=True)
    cfg=read(BASE/'configs'/f'{profile}.json')
    if not cfg: raise ValueError('Unknown profile')
    start=time.perf_counter(); save(output/'status.json',{'status':'running','command':command,'profile':profile})
    if not (output/'provenance.json').exists():save(output/'provenance.json',provenance())
    try:
        emit(output,'prepare',profile=profile)
        rows=prepare(output,cfg)
        traces,source,targets=sources(output,rows,cfg)
        if command=='train':
            save(output/'status.json',{'status':'completed','command':command,'profile':profile})
            return {'status':'trained','trajectories':len(traces)}
        candidates=read(output/'candidates.json')
        if command in ['full','smoke','discover'] and not (output/'evaluation_lock.json').exists():
            candidates=discovery_phase(output,traces,cfg)
            if profile=='full':
                from .independent import discovery_grid
                discovery_grid(traces,output/'independent',cfg)
        if candidates is None: raise ValueError('Run discover before validate/evaluate')
        if command=='discover':
            save(output/'status.json',{'status':'completed','command':command,'profile':profile})
            return {'candidates':{g:len(v) for g,v in candidates.items()}}
        knowledge=read(output/'knowledge_groups.json')
        if knowledge is None or command=='validate' and not (output/'evaluation_lock.json').exists():
            knowledge={}
            for group,items in candidates.items():
                if group=='G9': knowledge[group]=items; continue
                location=output/'validation'/group; location.mkdir(parents=True,exist_ok=True)
                emit(output,'validation_started',group=group,candidates=len(items))
                knowledge[group]=validate(items,rows['validation'],targets,[r['patient_id'] for r in rows['discovery']],cfg,location)
            save(output/'knowledge_groups.json',knowledge)
        if command=='validate':
            save(output/'status.json',{'status':'completed','command':command,'profile':profile})
            return {'validated':sum(e['validation_status']=='active' for es in knowledge.values() for e in es)}
        result=evaluate(output,rows,targets,knowledge,traces,cfg)
        if command in ['full','smoke','ablation']: interventions(output,rows,targets,knowledge,cfg)
        if command in ['full','smoke','transfer']: transfer(output,rows,targets,knowledge,cfg)
        economics(output,cfg)
        from .reporting import reports
        reports(output)
        save(output/'status.json',{'status':'completed','command':command,'profile':profile,'wall_seconds':time.perf_counter()-start})
        return {'profile':profile,'trajectory_count':len(traces),'groups_completed':sum(r['status']=='completed' for r in result),
                'active_experiences':sum(e['validation_status']=='active' for es in knowledge.values() for e in es)}
    except Exception as exc:
        save(output/'status.json',{'status':'failed','command':command,'error':type(exc).__name__,'message':str(exc)})
        journal(output/'events.jsonl',{'kind':'error','error':type(exc).__name__,'message':str(exc)})
        raise


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('command',choices=['smoke','discover','validate','train','evaluate','ablation','transfer','economics','full'])
    parser.add_argument('--profile',choices=['smoke','standard','full'],default='smoke')
    parser.add_argument('--output',default=os.getenv('ECG_EXPERIENCE_OUTPUT',str(ROOT/'web/runtime/experience/runs/smoke')))
    args=parser.parse_args()
    print(json.dumps(run(args.profile,args.output,args.command),ensure_ascii=False))


if __name__=='__main__': main()
