"""Read real research artifacts and schedule bounded, resumable local CLI jobs."""
from __future__ import annotations
import asyncio
from .ownership import owner_key
import gzip
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import uuid
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Literal
from research_extensions.experience.common import ROOT, read, save, jsonl, evaluation_rows


class RunRequest(BaseModel):
    profile: Literal['smoke','standard','full']='smoke'
    command: Literal['smoke','discover','validate','train','evaluate','ablation','transfer','economics','full']='smoke'


class CompareRequest(BaseModel):
    beat_id: str
    seed: int=17
    group: Literal['G6','G8']='G8'


def artifact_root():
    override = os.getenv('ECG_EXPERIENCE_OUTPUT')
    if override:
        return Path(override).resolve()
    return ROOT / 'results/experience/standard'


def job_root():
    return ROOT / 'web/runtime/experience'


def training_ready():
    return all((ROOT / 'data/processed/mitdb44_nv_v1' / f'{part}.npz').is_file()
               for part in ('train', 'val'))


def allow_discovery():
    return (os.getenv('EXPERIENCE_EXTERNAL_DATA_AUTHORIZED') == '1'
            and bool(os.getenv('EXPERIENCE_MODEL'))
            and bool(os.getenv('EXPERIENCE_API_KEY') or os.getenv('OPENAI_API_KEY')))


def trajectory_paths(base):
    return sorted(base.glob('trajectories_*.jsonl')) or sorted(base.glob('trajectories_*.jsonl.gz'))


def trajectory_lines(path):
    opener = gzip.open if path.suffix == '.gz' else open
    with opener(path, 'rt', encoding='utf-8') as stream:
        yield from stream


def flattened(base):
    return [e for group,items in read(base/'knowledge_groups.json',{}).items() if group!='G9' for e in items]


def create_experience_router():
    router=APIRouter(prefix='/api/experience',tags=['Experience Lab'])
    gate=threading.Lock()

    @router.get('/overview')
    def overview():
        base=artifact_root(); knowledge=flattened(base); cfg=read(base/'config.json',{})
        index=read(base/'trajectory_index.json',{})
        count=sum(v['count'] for v in index.values()) if index else sum(
            1 for path in trajectory_paths(base) for _ in trajectory_lines(path))
        evaluations=evaluation_rows(base)
        baseline=next((r for r in evaluations if r['group']=='G2' and r.get('mode')=='zero_shot'),None)
        enhanced=next((r for r in evaluations if r['group']=='G8' and r.get('mode')=='zero_shot' and r['status']=='completed'),None)
        active=sum(e['validation_status']=='active' for e in knowledge)
        return {'status':read(base/'status.json',{'status':'not_run'}),'profile':cfg.get('profile'),'seeds':cfg.get('seeds',[]),
                'trajectory_count':count,'candidate_count':len(knowledge),'validated_count':active,
                'rejected_count':sum(e['validation_status']=='rejected' for e in knowledge),
                'validation_rate':active/len(knowledge) if knowledge else None,
                'saving_rate':1-enhanced['metrics']['decision_cost']/baseline['metrics']['decision_cost'] if enhanced and baseline and baseline['metrics']['decision_cost'] else None,
                'recall_change':enhanced['metrics']['abnormal_recall']-baseline['metrics']['abnormal_recall'] if enhanced and baseline and enhanced['metrics']['abnormal_recall'] is not None and baseline['metrics']['abnormal_recall'] is not None else None,
                'evaluations':evaluations,'source':'experience/'+str(cfg.get('profile','local')), 'training_ready':training_ready(), 'discovery_ready':training_ready() and allow_discovery(),'scope':'MIT-BIH N/V 开发患者；离线回放；非临床诊断',
                'discovery':{g:read(base/'discovery'/g/'status.json',{'status':'not_run'}) for g in ['G4','G5','G7','G8']},
                'training_curves':[{'seed':seed,**read(base/f'source_{seed}.json',{})} for seed in cfg.get('seeds',[])]}

    @router.get('/trajectories')
    def trajectories(offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100),policy:str|None=None,seed:int|None=None):
        base=artifact_root(); result=[]; total=0
        for path in trajectory_paths(base):
            if seed is not None and path.name.split('.')[0]!=f'trajectories_{seed}': continue
            for line in trajectory_lines(path):
                t=json.loads(line)
                if policy and t['source_policy']!=policy: continue
                if offset<=total<offset+limit:result.append(t)
                total+=1
        return {'total':total,'items':result}

    @router.get('/knowledge')
    def knowledge():
        return {'items':flattened(artifact_root())}

    @router.get('/knowledge/{identifier}')
    def knowledge_one(identifier:str):
        e=next((e for e in flattened(artifact_root()) if e['experience_id']==identifier),None)
        if not e: raise HTTPException(404,'经验不存在')
        return e

    @router.get('/graph')
    def graph():
        nodes=[];links=[]
        for e in flattened(artifact_root()):
            identifier=e['experience_id']; action=e['recommended_action']
            nodes.append({'id':identifier,'name':identifier,'category':0,'value':e['validation_status'],'experience':e})
            nodes.append({'id':identifier+':condition','name':' / '.join(c['field'] for c in e['conditions']),'category':1})
            nodes.append({'id':identifier+':action','name':action,'category':2})
            links.extend([{'source':identifier+':condition','target':identifier},{'source':identifier,'target':identifier+':action'}])
        return {'nodes':nodes,'links':links}

    @router.get('/economics')
    def economics(): return read(artifact_root()/'economics.json',{'methods':[],'reuse_estimates':[]})

    @router.post('/compare')
    def compare(payload:CompareRequest):
        base=artifact_root()
        if not (base/'evaluation.npz').exists():raise HTTPException(409,'原始研究缓存未就绪；先执行本地实验')
        from research_extensions.experience.data import load_rows
        from research_extensions.experience.environment import rollout
        from research_extensions.experience.memory import Memory
        rows=load_rows(base,['evaluation'])
        row=next((r for r in rows['evaluation'] if r['beat_id']==payload.beat_id),None)
        if row is None:raise HTTPException(404,'仅支持本轮已锁定评价心拍')
        path=base/f'target_{payload.seed+10000}.pt'
        if not path.exists():raise HTTPException(404,'种子检查点不存在')
        import torch
        from research_extensions.experience.policies import DQN
        policy=DQN(payload.seed+10000);policy.network.load_state_dict(torch.load(path,weights_only=True))
        e=read(base/'knowledge_groups.json',{}).get(payload.group,[])
        baseline=rollout(row,deepcopy(policy),payload.seed,'comparison')
        enhanced=rollout(row,deepcopy(policy),payload.seed,'comparison',Memory(e))
        return {'beat_id':payload.beat_id,'record_id':str(row['record_id']),'waveform':row['waveform'].tolist(),
                'baseline':baseline,'enhanced':enhanced,'active_experiences':len(Memory(e).experiences),
                'event_mode':'actual backend replay transitions; playback controls are client-side'}

    @router.get('/cases')
    def cases():
        base=artifact_root(); manifest=read(base/'split_manifest.json',{})
        return {'items':manifest.get('sample_ids',{}).get('evaluation',[])[:100]}

    owners = {}

    def schedule(payload, owner):
        if not training_ready():
            raise HTTPException(409, '重新训练需本地 train.npz 与 val.npz，历史结果可直接浏览')
        if payload.command in ['discover','full','smoke'] and not allow_discovery():
            raise HTTPException(409, '外部经验发现需单独授权并配置模型和密钥')
        if os.getenv("ECG_EXPERIENCE_ENABLE_JOBS") != "1":
            raise HTTPException(403, "请在独立研究环境启用任务")
        identifier=uuid.uuid4().hex
        jobs=job_root()/'jobs'
        jobs.mkdir(parents=True, exist_ok=True)
        output=job_root()/'runs'/payload.profile
        if not gate.acquire(blocking=False):
            raise HTTPException(409,'已有研究任务正在运行')
        try:
            save(jobs/f'{identifier}.json',{'id':identifier,'status':'queued','profile':payload.profile,'command':payload.command})
        except Exception:
            gate.release()
            raise
        owners[identifier] = owner
        def work():
            try:
                save(jobs/f'{identifier}.json',{'id':identifier,'status':'running'})
                with (jobs/f'{identifier}.log').open('w',encoding='utf-8') as log:
                    process=subprocess.run([sys.executable,'-B','-X','utf8','-m','research_extensions.experience',payload.command,
                                            '--profile',payload.profile,'--output',str(output)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
                save(jobs/f'{identifier}.json',{'id':identifier,'status':'completed' if process.returncode==0 else 'failed','exit_code':process.returncode})
            except Exception as exc:save(jobs/f'{identifier}.json',{'id':identifier,'status':'failed','error':type(exc).__name__})
            finally:gate.release()
        try:
            threading.Thread(target=work,daemon=True).start()
        except Exception:
            gate.release()
            raise
        return {'id':identifier,'status':'queued'}

    @router.post('/experiments/run')
    def run_experiment(payload:RunRequest, owner: str = owner_key):return schedule(payload, owner)

    @router.post('/discover')
    def discover_api(payload:RunRequest, owner: str = owner_key):return schedule(payload.model_copy(update={'command':'discover'}), owner)

    @router.post('/validate')
    def validate_api(payload:RunRequest, owner: str = owner_key):return schedule(payload.model_copy(update={'command':'validate'}), owner)

    @router.get('/experiments/{identifier}')
    def job(identifier:str, owner: str = owner_key):
        if owners.get(identifier) != owner:
            raise HTTPException(404, "任务不存在")
        if not __import__('re').fullmatch('[a-f0-9]{32}',identifier):raise HTTPException(422,'任务编号无效')
        base=job_root(); result=read(base/'jobs'/f'{identifier}.json')
        if result is None:raise HTTPException(404,'任务不存在')
        return {**result, "log": ""}

    @router.get('/events')
    async def events(after:int=Query(0,ge=0),once:bool=False):
        async def stream():
            cursor=after
            while True:
                base=artifact_root(); records=jsonl(base/'events.jsonl')
                for p in sorted((base/'discovery').glob('*/events.jsonl')):records.extend(jsonl(p))
                records.sort(key=lambda e:e['time_unix'])
                for i,event in enumerate(records[cursor:],start=cursor):
                    yield f'id: {i+1}\ndata: {json.dumps(event,ensure_ascii=False)}\n\n'
                cursor=len(records)
                if once: break
                yield ': heartbeat\n\n'
                await asyncio.sleep(2)
        return StreamingResponse(stream(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})
    return router
