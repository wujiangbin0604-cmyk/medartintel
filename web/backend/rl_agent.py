"""V7 tasks, real tool events, frozen policies and bounded background training."""
import asyncio
import re
from .ownership import owner_key
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import lru_cache
import json
import os
import threading
import time
from uuid import uuid4
import numpy as np
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Literal
from src.rl_agent.common import ARTIFACTS, read, write
from src.rl_agent.data.evidence_cache import EvidenceCache
from src.rl_agent.data.tools import ModelTools, LiveSource,LazyLiveSource
from src.rl_agent.envs.ecg_analysis_env import LiveECGAnalysisEnv
from src.rl_agent.envs.action_registry import NAMES, COSTS
from src.rl_agent.deployment.policy_registry import list_policies, load_policy
from src.rl_agent.deployment.llm_provider import LLMProvider, LLMPolicy
from research_extensions.rhythm_fusion.src.data import rhythm_at, event_positions
from .task_scope import ScopedLiveECGAnalysisEnv
from src.rl_agent.deployment.evidence_facts import FactRegistry
from src.rl_agent.deployment.contracts import SessionSchema, SCHEMAS
from src.rl_agent.deployment.task_acceptance import initial_status, requirement_met


class SessionRequest(BaseModel):
    title: str = Field(default="心拍分析", max_length=100)


class TaskRequest(BaseModel):
    session_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{32}$")
    heartbeat_id: str = Field(min_length=1,max_length=80)
    policy_id: str = Field(default="rule",pattern=r"^[a-zA-Z0-9_-]+$")
    budget: float = Field(default=.5,gt=0,le=2)
    message: str = Field(default="分析当前心拍",max_length=3000)
    mode: Literal["RULE_AGENT","RL_AGENT","LLM_AGENT","HYBRID_AGENT"] = "RL_AGENT"
    protocol: Literal['legacy','nsv','nsvf']='legacy'
    outer_fold:int=Field(default=0,ge=0,le=4)
    task_kind: Literal['single_beat','compare','rr','conflict','multi_turn','report','budget','trace']='single_beat'
    required_tools:list[Literal['RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY']]|None=Field(default=None,max_length=7)


class TrainRequest(BaseModel):
    algorithm: Literal["dqn","double_dqn","dueling_double_dqn","qr_dqn"] = "double_dqn"
    steps: int = Field(default=25000,ge=2000,le=500000)
    seed: int = Field(default=42,ge=0,le=2147483647)
    learning_rate: float = Field(default=.0003,gt=0,le=.1)
    gamma: float = Field(default=.99,ge=0,le=1)
    batch_size: int = Field(default=128,ge=8,le=512)
    buffer_size: int = Field(default=100000,ge=512,le=100000)
    budget: float = Field(default=.5,gt=0,le=2)
    cost_lambda: float = Field(default=1.,ge=0,le=10)
    incorrect: float = Field(default=2.,ge=0,le=10)
    abstention: float = Field(default=.3,ge=0,le=10)
    correct: float = Field(default=1.,ge=0,le=10)
    quantiles: Literal[50,100,200] = 50


def create_agent_router(service):
    router=APIRouter(tags=["V7 ECG Agent"])
    tasks, sessions, runs = {}, {}, {}
    session_owners = {}

    def public_policy(entry):
        return {k: v for k, v in entry.items() if k not in ("checkpoint", "cache_folder")}
    lock=threading.RLock()
    workers=ThreadPoolExecutor(max_workers=2,thread_name_prefix="ecg-agent")
    trainer=ThreadPoolExecutor(max_workers=1,thread_name_prefix="ecg-rl")

    @lru_cache(maxsize=4)
    def cache(folder=None): return EvidenceCache.load(folder)

    @lru_cache(maxsize=4)
    def tools(folder=None,bundle='final'):
        if folder:
            from src.rl_agent.data.nested_tools import NestedTools
            from pathlib import Path
            return NestedTools(Path(folder).parent,bundle)
        return ModelTools()

    def task_folder(request):
        entry=next((p for p in list_policies() if p['policy_id']==request.policy_id),{})
        if entry.get('version')=='nested_v2':return entry['cache_folder']
        if request.protocol!='legacy':return str(ARTIFACTS/'nested_v2'/request.protocol/f'fold{request.outer_fold}/cache')
        return None

    def get_task(task_id, owner):
        if not re.fullmatch("[0-9a-f]{32}", task_id):
            raise HTTPException(404, "Task not found")
        with lock:
            task = tasks.get(task_id)
            if task is None:
                base = (ARTIFACTS / "tasks_v3").resolve()
                path = (base / task_id / "task.json").resolve()
                if not path.is_relative_to(base) or not path.is_file():
                    raise HTTPException(404, "Task not found")
                task = read(path)
            if task.get("_owner") != owner or task.get("task_id") != task_id:
                raise HTTPException(404, "Task not found")
            tasks[task_id] = task
            return task

    def emit(task,event_type,**payload):
        with lock:
            event={"event_type":event_type,"task_id":task["task_id"],"policy_id":task["policy_id"],
                   "timestamp":datetime.now(timezone.utc).isoformat(),"step":payload.get("step",0),**payload}
            event["event_id"]=len(task["events"])
            task["events"].append(event)

    def execute(task,request):
        task_started=time.perf_counter()
        active_stage='INITIALIZATION'
        stage_started=task_started
        task['stages']={}
        task['completion']=initial_status()
        registry=FactRegistry(task['task_id'])
        has_previous=False
        try:
            folder=task_folder(request);c=cache(folder)
            i=c.lookup[request.heartbeat_id]
            rid=str(c.arrays["record_id"][i]); sample=int(c.arrays["annotation_sample"][i])
            signal=service.store.beat(rid,sample,"nsvf",require_model_eligibility=False)
            context=service.store.signal_context(rid)
            positions=event_positions(context.record.annotations['sample'],context.record.annotations['symbol'])
            bundle='final'
            if folder and str(c.groups[i]) in c.manifest['protocol']['partitions']['policy_train']:
                lineage=read(__import__('pathlib').Path(folder)/'lineage.json')
                bundle='inner'+str(next(v['inner_fold'] for v in lineage if v['role']=='policy_train_oof' and str(c.groups[i]) in v['prediction_patients']))
            task['cache_folder']=folder;task['base_bundle']=bundle
            source=LazyLiveSource(tools(folder,bundle),signal['filtered_amplitude_mv'],
                 lambda:rhythm_at(positions,sample,context.record.fs)[:2],bool(np.searchsorted(positions,sample)>=1),str(c.groups[i]),request.heartbeat_id)
            policy=LLMPolicy(request.message,task['task_id']) if request.mode=="LLM_AGENT" else load_policy("rule" if request.mode=="RULE_AGENT" else request.policy_id)
            conversation=[]
            if request.session_id:
                with lock:
                    for previous_id in sessions[request.session_id]['task_ids'][-4:]:
                        previous=tasks.get(previous_id,{})
                        if previous_id==task['task_id'] or not previous.get('completion',{}).get('classification_completed',previous.get('status')=='Completed'):continue
                        if previous.get('heartbeat_id')!=request.heartbeat_id:continue
                        previous_report=previous.get('report',{})
                        compact={key:previous_report.get(key) for key in ('status','prediction','probabilities','tool_path','evidence','budget','cost')}
                        compact.update(task_id=previous_id,heartbeat_id=previous['heartbeat_id'])
                        conversation.append({'state':compact})
                        has_previous=True
            if request.task_kind=='multi_turn' and not has_previous:
                raise ValueError('Multi-turn update requires a valid previous decision for the same heartbeat')
            provider=LLMProvider(task['task_id']) if request.mode in ('HYBRID_AGENT','LLM_AGENT') else None
            if provider:
                active_stage='TASK_PARSING';stage_started=time.perf_counter()
                task["parsed_task"]=provider.parse(request.message,conversation)
                task['llm_task_metadata']=provider.last_metadata
                task['stages'][active_stage]={'status':'Completed','elapsed_ms':1000*(time.perf_counter()-stage_started)}
                emit(task,'task_parsed',parsed_task=task['parsed_task'])
            parsed=task.get('parsed_task',{});required=list(request.required_tools if request.required_tools is not None else parsed.get('requested_tools',[]))
            if request.task_kind in ('compare','conflict'):required=list(dict.fromkeys(required+['RUN_CNN','RUN_RF']))
            if request.task_kind=='rr':required=list(dict.fromkeys(required+['ANALYZE_RR']))
            # Explicit structured scope is authoritative; language can reduce the budget only.
            actual_budget=min(request.budget,parsed.get('requested_budget') or request.budget)
            env=ScopedLiveECGAnalysisEnv(source,budget=actual_budget,training=False,required_tools=required)
            task["waveform"]={k:signal[k] for k in ("record_id","annotation_sample","filtered_amplitude_mv","window_time_relative_seconds")}
            task["status"]="Running"
            registry=FactRegistry(task['task_id'],c.manifest.get('classes',list('NSVF')))
            active_stage='POLICY_EXECUTION';stage_started=time.perf_counter()
            obs,info=env.reset(seed=42)
            emit(task,"state_updated",**info)
            start=time.perf_counter()
            while not env.done:
                with lock:
                    if task.get("cancel_requested"):
                        task["status"]="Cancelled"
                        emit(task,"cancelled")
                        return
                q,z=(policy.values(obs) if hasattr(policy,"values") else (None,None))
                action=policy.select(obs,env.action_masks(),info)
                if isinstance(policy,LLMPolicy):
                    task.setdefault('llm_action_metadata',[]).append(policy.provider.last_metadata)
                emit(task,"action_selected",step=env.steps+1,action=NAMES[action],action_mask=env.action_masks().tolist(),
                     q_values=q.tolist() if q is not None else None,quantiles=z.tolist() if z is not None and z.shape[-1]>1 else None,
                     state_summary=info["state_summary"],remaining_budget=env.remaining)
                if action<7: emit(task,"tool_started",step=env.steps+1,action=NAMES[action])
                t=time.perf_counter()
                obs,_,_,_,info=env.step(action)
                row=env.trajectory[-1]
                row.update(q_values=q.tolist() if q is not None else None, quantiles=z.tolist() if z is not None and z.shape[-1]>1 else None,
                           tool_elapsed_ms=1000*(time.perf_counter()-t))
                task["trajectory"].append(row)
                if action<7:
                    registry.record({'task_id':task['task_id'],'evidence_id':NAMES[action],'source_tool':NAMES[action],
                        'status':'Completed','values':info['evidence'][NAMES[action]],'elapsed_ms':row['tool_elapsed_ms']})
                    task['evidence_registry']=registry.export()
                    task['completion']['tools_completed']=env.scope()['satisfied']
                    emit(task,"tool_completed",step=env.steps,action=NAMES[action],elapsed_ms=row["tool_elapsed_ms"],result=info["evidence"][NAMES[action]])
                    emit(task,"evidence_updated",step=env.steps,evidence=info["evidence"])
                emit(task,"state_updated",step=env.steps,**info)
            task['stages'][active_stage]={'status':'Completed','elapsed_ms':1000*(time.perf_counter()-stage_started)}
            task['completion']['classification_completed']=True
            task['completion']['tools_completed']=env.scope()['satisfied']
            task.update(result=info,elapsed_ms=1000*(time.perf_counter()-start))
            emit(task,"decision_completed",step=env.steps,**info)
            s=info["state_summary"]
            task["report"]={"status":"accepted" if info["accepted"] else "abstained",
                   "prediction":"NSVF"[s["prediction"]] if s["prediction"] is not None else None,
                   "probabilities":s["probabilities"],"tool_path":[x["action"] for x in task["trajectory"]],
                   "cost":env.cost,"budget":env.initial_budget,"policy_id":task["policy_id"],"analysis_scope":env.scope(),
                   "evidence":info["evidence"],"interpretation":"离线心拍研究分析；独立患者温度校准。" if folder else "离线心拍研究分析；概率未完成V7校准。",
                   "model_versions":c.manifest["checkpoint_hashes"]}
            task['report']['classes']=c.manifest.get('classes',list('NSVF'))
            task['report']['calibration']='independent patient temperature calibration' if folder else 'legacy uncalibrated'
            registry.successful.add('TASK')
            for field,value,unit in [('cost',env.cost,'cost'),('budget',env.initial_budget,'cost'),
                 ('remaining_budget',env.remaining,'cost'),('tool_calls',sum(x['action'] not in ('ACCEPT','ABSTAIN') for x in task['trajectory']),'count')]:
                registry.add('CONTROLLER',field,value,unit,'TASK')
            if task['trajectory'] and task['trajectory'][-1].get('q_values') is not None:
                registry.successful.add('POLICY')
                for name,value in zip(NAMES,task['trajectory'][-1]['q_values']):
                    registry.add('RL_POLICY','action_value.'+name,value,'utility','POLICY')
            task['evidence_registry']=registry.export()
            task['stages']['EVIDENCE_REGISTRY']={'status':'Completed','elapsed_ms':0}
            active_stage='REPORT_GENERATION';stage_started=time.perf_counter()
            if provider:
                task["report"]["llm_summary"]=provider.report(info['evidence'],conversation,task=request.message,scope=env.scope(),classes=task['report']['classes'],registry=registry)
            else:
                task["report"]["structured_report"]=registry.deterministic_report()
            task['stages'][active_stage]={'status':'Completed','elapsed_ms':1000*(time.perf_counter()-stage_started)}
            task['completion'].update(workflow_completed=True,report_completed=True,schema_valid=True,evidence_valid=True,numeric_consistent=True)
            task['completion']['task_requirement_met']=requirement_met(request.task_kind,task,has_previous)
            task['end_to_end_ms']=1000*(time.perf_counter()-task_started)
            task['status']='Completed'
            emit(task,"report_generated",step=env.steps,report=task["report"])
        except Exception as exc:
            task.update(status="Failed",error=type(exc).__name__)
            task['stages'][active_stage]={'status':'Failed','elapsed_ms':1000*(time.perf_counter()-stage_started),'error':task['error']}
            if 'provider' in locals() and provider:
                task['failed_provider_metadata']=provider.last_metadata
            emit(task,"failed",error=task["error"],stage=active_stage,completion=task['completion'])
        finally:
            task['end_to_end_ms']=1000*(time.perf_counter()-task_started)
            write(ARTIFACTS/"tasks_v3"/task["task_id"]/"task.json",task)

    @router.post("/api/agent/sessions")
    def session(request:SessionRequest, owner: str = owner_key):
        sid=uuid4().hex
        session_owners[sid] = owner
        sessions[sid]=SessionSchema(session_id=sid,title=request.title).model_dump()
        return sessions[sid]

    @router.get("/api/agent/contracts")
    def contracts():
        return {'version':'agent-v3','schemas':{name:model.model_json_schema() for name,model in SCHEMAS.items()}}

    @router.get("/api/agent/samples")
    def samples(protocol:Literal['legacy','nsv','nsvf']='legacy',outer_fold:int=Query(default=0,ge=0,le=4)):
        try:
            folder=None if protocol=='legacy' else str(ARTIFACTS/'nested_v2'/protocol/f'fold{outer_fold}/cache')
            c=cache(folder)
            from src.rl_agent.data.patient_split import indices_for
            ids=indices_for(c,"outer_evaluation")
            # Selection is label-blind, evenly spaced across the permitted pool.
            ids=ids[np.linspace(0,len(ids)-1,min(len(ids),100),dtype=int)]
            return {"samples":[{"heartbeat_id":str(c.ids[i]),"record_id":str(c.arrays["record_id"][i]),
                                "annotation_sample":int(c.arrays["annotation_sample"][i])} for i in ids],
                    "model_version":f"V7 nested {protocol} fold{outer_fold}" if folder else "V7 development fixed fold0",
                    "protocol":protocol,"outer_fold":outer_fold,"classes":c.manifest.get('classes',list('NSVF'))}
        except (OSError,ValueError) as exc: raise HTTPException(503,"研究资源不可用，请检查本地配置") from exc

    @router.post("/api/agent/tasks",status_code=202)
    def task(request:TaskRequest, owner: str = owner_key):
        try:
            if request.heartbeat_id not in cache(task_folder(request)).lookup: raise HTTPException(404,"Heartbeat not found")
            if request.mode not in ("LLM_AGENT",): load_policy("rule" if request.mode=="RULE_AGENT" else request.policy_id)
        except (OSError,ValueError) as exc: raise HTTPException(503,"研究资源不可用，请检查本地配置") from exc
        with lock:
            if sum(t["status"] in ("Queued","Running") for t in tasks.values())>=4:
                raise HTTPException(429,"Agent queue is full")
            if request.session_id and session_owners.get(request.session_id) != owner: raise HTTPException(404,"Session not found")
            tid=uuid4().hex
            effective_policy="rule" if request.mode=="RULE_AGENT" else "llm" if request.mode=="LLM_AGENT" else request.policy_id
            t={"task_id":tid,"session_id":request.session_id,"policy_id":effective_policy,"status":"Queued",
               "message":request.message,"heartbeat_id":request.heartbeat_id,"mode":request.mode,
               "protocol":request.protocol,"outer_fold":request.outer_fold,"task_kind":request.task_kind,
               "implementation_version":"agent-v3","completion":initial_status(),"events":[],"trajectory":[]}
            t["_owner"] = owner
            tasks[tid]=t
            if request.session_id: sessions[request.session_id]["task_ids"].append(tid)
            workers.submit(execute,t,request)
        return {"task_id":tid,"status":"Queued"}

    @router.get("/api/agent/tasks/{task_id}")
    def task_status(task_id:str, owner: str = owner_key):
        t=get_task(task_id, owner)
        with lock: return {k:v for k,v in t.items() if k not in ("events","trajectory","_owner","cache_folder","failed_provider_metadata")}

    @router.get("/api/agent/tasks/{task_id}/trajectory")
    def trajectory(task_id:str, owner: str = owner_key):
        with lock: return {"trajectory":list(get_task(task_id, owner)["trajectory"])}

    @router.get("/api/agent/tasks/{task_id}/evidence")
    def evidence(task_id:str, owner: str = owner_key): return get_task(task_id, owner).get("result",{}).get("evidence",{})

    @router.get("/api/agent/tasks/{task_id}/report")
    def report(task_id:str, owner: str = owner_key): return get_task(task_id, owner).get("report",{"status":"Pending"})

    @router.post('/api/agent/tasks/{task_id}/attribution')
    def attribution(task_id:str,action:Literal['RUN_CNN','RUN_FUSION']='RUN_CNN', owner: str = owner_key):
        import torch
        from pathlib import Path
        from research_extensions.rhythm_fusion.src.data import transform
        from research_extensions.rhythm_fusion.src.models import forward
        t=get_task(task_id, owner);evidence=t.get('result',{}).get('evidence',{})
        if action not in evidence:raise HTTPException(409,'Acquire this neural evidence before explaining it')
        a=0 if action=='RUN_CNN' else 4
        # Separate model instance keeps autograd work independent of live inference workers.
        folder=t.get('cache_folder')
        if folder:
            from src.rl_agent.data.nested_tools import NestedTools
            adapter=NestedTools(Path(folder).parent,t.get('base_bundle','final'))
            net,name=adapter.neural[a];scaler=adapter.scaler
        else:
            adapter=ModelTools();net,bundle,name=adapter.neural[a];scaler=bundle['scaler']
        rr=np.asarray(evidence.get('ANALYZE_RR',[np.nan]*7),np.float32);mask=np.isfinite(rr).astype(np.float32)
        x,r=transform(np.asarray(t['waveform']['filtered_amplitude_mv'],np.float32).reshape(1,1,253),rr[None],mask[None],scaler)
        x=torch.from_numpy(x);r=torch.from_numpy(r);target=int(np.argmax(evidence[action]));grads=[]
        for alpha in np.linspace(0,1,33):
            point=(x*float(alpha)).requires_grad_(True);value=forward(net,name,point,r)[0,target]
            grads.append(torch.autograd.grad(value,point)[0].detach())
        gradient=(torch.stack(grads)[1:]+torch.stack(grads)[:-1]).mean(0)/2
        ig=(x*gradient).numpy().reshape(-1)
        with torch.no_grad():difference=float(forward(net,name,x,r)[0,target]-forward(net,name,torch.zeros_like(x),r)[0,target])
        result={'action':action,'target_class':'NSVF'[target],'integrated_gradients':ig.astype(float).tolist(),
            'completeness_residual':difference-float(ig.sum()),'steps':32,
            'scope':'post-task explanation of acquired neural logit; standardized-zero waveform baseline; RR fixed; not additional MDP evidence or causal proof'}
        write(ARTIFACTS/'tasks'/task_id/f'ig_{action}.json',result);return result

    @router.post("/api/agent/tasks/{task_id}/cancel")
    def cancel(task_id:str, owner: str = owner_key):
        t=get_task(task_id, owner)
        with lock: t["cancel_requested"]=True
        return {"task_id":task_id,"status":t["status"],"cancel_requested":True}

    async def stream_events(request,t,after=0):
        cursor=after
        while True:
            if await request.is_disconnected(): return
            with lock:
                events=list(t["events"][cursor:]); status=t["status"]
            for event in events:
                cursor+=1
                yield f"id: {cursor}\ndata: {json.dumps(event,ensure_ascii=False,allow_nan=False)}\n\n"
            if status in ("Completed","Failed","Cancelled","Paused") and cursor>=len(t["events"]): return
            if not events: yield ": heartbeat\n\n"
            await asyncio.sleep(.15)

    @router.get("/api/agent/tasks/{task_id}/events")
    def events(task_id:str,request:Request,after:int=Query(default=0,ge=0), owner: str = owner_key):
        return StreamingResponse(stream_events(request,get_task(task_id, owner),after),media_type="text/event-stream",
                                  headers={"Cache-Control":"no-cache","X-Accel-Buffering":"no"})

    @router.get("/api/rl/policies")
    def policies(): return {"policies":[public_policy(p) for p in list_policies()],"training_enabled":os.getenv("ECG_RL_ENABLE_TRAINING")=="1"}

    @router.get("/api/rl/policies/{policy_id}")
    def policy(policy_id:str):
        p=next((p for p in list_policies() if p["policy_id"]==policy_id),None)
        if not p: raise HTTPException(404,"Policy not found")
        return public_policy(p)

    def run_training(run,request,resume=False):
        from src.rl_agent.training.train import train
        from src.rl_agent.envs.reward import RewardConfig
        run["status"]="Running"
        try:
            result=train(cache(),ARTIFACTS/"runs"/run["run_id"],request.algorithm,request.steps,request.seed,
                config={k:getattr(request,k) for k in ("learning_rate","gamma","batch_size","buffer_size","budget","quantiles")},
                reward=RewardConfig(correct=request.correct,incorrect=request.incorrect,abstention=request.abstention,cost_lambda=request.cost_lambda),
                callback=lambda row:emit(run,"training_update",**row), control=lambda:run.get("requested_status","Running"),resume=resume)
            run.update(result)
        except Exception as exc: run.update(status="Failed",error=type(exc).__name__)
        emit(run,"training_finished",status=run["status"])

    @router.post("/api/rl/training",status_code=202)
    def training(request:TrainRequest, owner: str = owner_key):
        if os.getenv("ECG_RL_ENABLE_TRAINING")!="1": raise HTTPException(403,"Enable ECG_RL_ENABLE_TRAINING=1 on the research host")
        with lock:
            if any(r["status"] in ("Queued","Running") for r in runs.values()): raise HTTPException(409,"Training is already active")
            rid=f"{request.algorithm}_seed{request.seed}_{uuid4().hex[:8]}"
            run={"run_id":rid,"task_id":rid,"policy_id":rid,"status":"Queued","events":[],"request":request.model_dump()}
            run["_owner"] = owner
            runs[rid]=run
            trainer.submit(run_training,run,request)
        return {"run_id":rid,"status":"Queued"}

    def get_run(rid, owner):
        if rid not in runs or runs[rid].get("_owner") != owner: raise HTTPException(404,"Run not found in this server process")
        return runs[rid]

    @router.get("/api/rl/training/{run_id}")
    def training_status(run_id:str, owner: str = owner_key): return {k:v for k,v in get_run(run_id, owner).items() if k not in ("events", "_owner")}

    @router.get("/api/rl/training/{run_id}/events")
    def training_events(run_id:str,request:Request,after:int=Query(default=0,ge=0), owner: str = owner_key):
        return StreamingResponse(stream_events(request,get_run(run_id, owner),after),media_type="text/event-stream")

    @router.post("/api/rl/training/{run_id}/{operation}")
    def training_control(run_id:str,operation:Literal["pause","cancel","resume"], owner: str = owner_key):
        r=get_run(run_id, owner)
        with lock:
            if operation=="resume":
                if r["status"]!="Paused": raise HTTPException(409,"Run is not paused")
                if any(x["status"] in ("Queued","Running") for x in runs.values()): raise HTTPException(409,"Training already active")
                r["requested_status"]="Running"; r["status"]="Queued"
                trainer.submit(run_training,r,TrainRequest(**r["request"]),True)
            else: r["requested_status"]="Paused" if operation=="pause" else "Cancelled"
        return {"run_id":run_id,"status":r["status"]}

    def experiments_data():
        return [{"experiment_id":p.parent.name,**read(p)} for p in sorted(ARTIFACTS.glob("suite_*/summary.json"))]

    @router.get("/api/rl/experiments")
    def experiments(): return {"experiments":experiments_data()}

    @router.get("/api/rl/experiments/{experiment_id}")
    def experiment(experiment_id:str):
        result=next((e for e in experiments_data() if e["experiment_id"]==experiment_id),None)
        if not result: raise HTTPException(404,"Experiment not found")
        return result

    @router.get("/api/rl/history")
    def histories():
        return {"runs":[{"run_id":p.parent.name,"history":read(p)} for p in sorted((ARTIFACTS/"runs").glob("*/history.json")) if not re.search(r"_seed[0-9]+_[a-f0-9]{8}$", p.parent.name)]}

    @router.get("/api/rl/trajectories")
    def trajectories():
        return {"trajectories":[{"source":p.parent.name,"cases":read(p)} for p in ARTIFACTS.glob("suite_*/*/trajectories.json")]}

    @router.get("/api/rl/transition-matrix")
    def transitions():
        m=np.zeros((9,9),int)
        for p in ARTIFACTS.glob("suite_*/*/predictions.json"):
            for row in read(p):
                for a,b in zip(row["path"],row["path"][1:]): m[NAMES.index(a),NAMES.index(b)]+=1
        probability=np.divide(m,m.sum(1,keepdims=True),out=np.zeros_like(m,dtype=float),where=m.sum(1,keepdims=True)>0)
        return {"actions":NAMES,"counts":m.tolist(),"probabilities":probability.tolist(),"scope":"pooled executed evaluation paths"}

    @router.get("/api/rl/{analysis}")
    def analysis_results(analysis:Literal["policy-consistency","representation-analysis","transfer-results"]):
        p=ARTIFACTS/"analysis"/f"{analysis}.json"
        return read(p) if p.is_file() else {"status":"Planned","message":"尚未执行此研究，当前无实验数值。"}

    return router
