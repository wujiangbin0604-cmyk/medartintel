import React, { useEffect, useRef, useState } from 'react';
import { Alert, Button, Input, InputNumber, Select, Slider, Space, Tag } from 'antd';
import { Link } from '@umijs/max';
import { Chart } from '@/components/Research';
import { request } from '@/services/api';
import './index.less';
import {AgentEvidence,CompareLanes} from './AgentExtras';

const actions = ['RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY','ACCEPT','ABSTAIN'];
const labels = ['CNN 形态','随机森林','逻辑回归','历史 RR','节律融合','信号质量','形态特征','接受结果','主动拒识'];
const pct = (v: number | null) => v == null ? '—' : `${(v*100).toFixed(1)}%`;
const rrLabels=['当前RR / s','前一RR / s','当前/前一','当前/历史中位数','历史中位数 / s','历史MAD / s','相对历史变化'];
const post = <T,>(url: string, data: unknown) => request<T>(url,{method:'POST',body:JSON.stringify(data)});

export default function Agent() {
  const [samples,setSamples] = useState<any[]>([]), [policies,setPolicies] = useState<any[]>([]);
  const [beat,setBeat] = useState(''), [policy,setPolicy] = useState('rule'), [budget,setBudget] = useState(.5);
  const [message,setMessage] = useState('分析当前心拍，展示获取证据的过程'), [error,setError] = useState('');
  const [task,setTask] = useState<any>(), [steps,setSteps] = useState<any[]>([]), [events,setEvents] = useState<any[]>([]);
  const [cursor,setCursor] = useState(0), [playing,setPlaying] = useState(false), [speed,setSpeed] = useState(1);
  const [busy,setBusy] = useState(false), [history,setHistory] = useState<any[]>([]), [comparisons,setComparisons] = useState<any[]>([]);
  const [protocol,setProtocol]=useState('legacy'),[fold,setFold]=useState(0),[mode,setMode]=useState('RL_AGENT');
  const [ig,setIg]=useState<any>(),[tau,setTau]=useState(.2);
  const [taskKind,setTaskKind]=useState('single_beat');
  const stream = useRef<EventSource>(), session = useRef<string>(), alive = useRef(true);
  const activeTask=useRef<string>(),generation=useRef(0);
  useEffect(() => {
    alive.current=true;
    Promise.all([request<any>(`/api/agent/samples?protocol=${protocol}&outer_fold=${fold}`),request<any>('/api/rl/policies'),post<any>('/api/agent/sessions',{})])
      .then(([s,p,t]) => { if (!alive.current) return; setSamples(s.samples);setBeat(s.samples[0]?.heartbeat_id || '');setPolicies(p.policies);session.current=t.session_id; })
      .catch(e => setError(e.message));
    return () => { alive.current=false;stream.current?.close(); };
  },[protocol,fold]);
  const availablePolicies=policies.filter(p=>p.version==='nested_v2'?p.protocol===protocol&&p.outer_fold===fold:protocol==='legacy'||['rule','cnn_only','fixed_fusion','random'].includes(p.policy_id));
  useEffect(() => {
    if (!playing) return;
    const timer=window.setInterval(() => setCursor(i => { if(i>=steps.length-1){setPlaying(false);return i;}return i+1; }),1000/speed);
    return () => window.clearInterval(timer);
  },[playing,speed,steps.length]);
  const load = async (id: string,activate=false) => {
    if(activate){generation.current+=1;activeTask.current=id;stream.current?.close();setBusy(false);}
    if(activeTask.current!==id)return;
    const [t,s] = await Promise.all([request<any>(`/api/agent/tasks/${id}`),request<any>(`/api/agent/tasks/${id}/trajectory`)]);
    if (!alive.current||activeTask.current!==id) return;
    setTask(t);setSteps(s.trajectory);setIg(undefined);setCursor(Math.max(0,s.trajectory.length-1));
  };
  const run = async () => {
    const version=++generation.current;activeTask.current=undefined;
    setBusy(true);setError('');setSteps([]);setEvents([]);setComparisons([]);setIg(undefined);stream.current?.close();
    try {
      const t=await post<any>('/api/agent/tasks',{session_id:session.current,heartbeat_id:beat,policy_id:policy,budget,message,mode,protocol,outer_fold:fold,task_kind:taskKind});
      if(version!==generation.current)return;
      activeTask.current=t.task_id;
      setTask(t);setHistory(h => [{...t,beat,policy},...h]);
      const es=new EventSource(`/api/agent/tasks/${t.task_id}/events`);stream.current=es;
      es.onmessage = async e => {
        if(activeTask.current!==t.task_id)return;
        const event=JSON.parse(e.data);setEvents(v => [...v,event]);
        if(event.event_type==='state_updated') await load(t.task_id);
        if(['report_generated','failed','cancelled'].includes(event.event_type)){
          es.close();setBusy(false);await load(t.task_id);
          if(event.error)setError(event.error);
        }
      };
      es.onerror = () => {es.close();if(activeTask.current!==t.task_id)return;setBusy(false);load(t.task_id).catch(e=>setError(e.message));};
    } catch(e){setError((e as Error).message);setBusy(false);}
  };
  const compare = async () => {
    setBusy(true);setError('');
    const selected=['rule',...['dqn','double_dqn','qr_dqn'].map(a=>(availablePolicies.find(p=>p.algorithm===a&&p.seed===42)||availablePolicies.find(p=>p.algorithm===a))?.policy_id)].filter(Boolean);
    try {
      const result=await Promise.all(selected.map(async p => {
        const t=await post<any>('/api/agent/tasks',{heartbeat_id:beat,policy_id:p,budget,message:'同拍策略比较',protocol,outer_fold:fold});
        for(let i=0;i<120;i++){
          const d=await request<any>(`/api/agent/tasks/${t.task_id}`);
          if(['Completed','Failed','Cancelled'].includes(d.status))return {...d,...await request<any>(`/api/agent/tasks/${t.task_id}/trajectory`)};
          if(!alive.current)return null;
          await new Promise(r=>window.setTimeout(r,250));
        }
        throw new Error('策略比较超时');
      }));
      if(alive.current)setComparisons(result.filter(Boolean));
    }catch(e){setError((e as Error).message);}finally{if(alive.current)setBusy(false);}
  };
  const row=steps[cursor], state=row?.state_summary, evidence=row?.evidence || {};
  const wave=task?.waveform;
  const q=row?.q_values;
  const explain=async()=>{try{setIg(await post<any>(`/api/agent/tasks/${task.task_id}/attribution`,{}));}catch(e){setError((e as Error).message);}};
  return <main className="v7-agent">
    <header className="agent-top"><div><span className="agent-version">MedArtIntel V7</span><h1>智能心电 Agent</h1><p>在预算内选择 ECG 工具，查看决策轨迹与证据报告。</p></div><Space wrap><Tag color="purple">{policy}</Tag><Tag color={busy?'processing':'cyan'}>{busy?'正在获取证据':task?.status || '等待任务'}</Tag><Link to="/rl-lab">强化学习实验室</Link><Link to="/agent-lab">Agent Research Lab</Link><Link to="/experience-lab">经验认知实验室</Link></Space></header>
    {error?<Alert type="error" title={error} closable onClose={()=>setError('')} />:null}
    <div className="agent-workbench">
      <aside className="agent-controls"><h2>任务与上下文</h2><label>研究协议<Select aria-label="Agent协议" value={protocol} onChange={v=>{setProtocol(v);setPolicy('rule');setTask(undefined);setSteps([]);setIg(undefined);}} options={[{value:'legacy',label:'原型开发协议'},{value:'nsv',label:'正式 N/S/V'},{value:'nsvf',label:'正式 N/S/V/F'}]}/></label>{protocol!=='legacy'?<label>外层折<Select aria-label="Agent外层折" value={fold} onChange={v=>{setFold(v);setPolicy('rule');}} options={[0,1,2,3,4].map(value=>({value,label:`Fold ${value}`}))}/></label>:null}<label>Agent模式<Select aria-label="Agent模式" value={mode} onChange={setMode} options={['RULE_AGENT','RL_AGENT','LLM_AGENT','HYBRID_AGENT'].map(value=>({value,label:value}))}/></label><label>真实心拍<Select aria-label="Agent真实心拍" showSearch value={beat||undefined} onChange={setBeat} options={samples.map(s=>({value:s.heartbeat_id,label:`记录 ${s.record_id} / ${s.annotation_sample}`}))} /></label>
        <label>证据获取策略<Select aria-label="Agent策略" value={policy} onChange={setPolicy} options={availablePolicies.map(p=>({value:p.policy_id,label:p.policy_id}))} /></label>
        <label>分析预算<InputNumber aria-label="分析预算" value={budget} min={.02} max={2} step={.05} onChange={v=>setBudget(v||.5)} /></label>
        <div className="agent-dialogue"><span>分析任务</span><Select aria-label="分析任务类型" value={taskKind} onChange={setTaskKind} options={[
      {value:'single_beat',label:'单拍分析'},{value:'compare',label:'模型比较'},{value:'rr',label:'RR 节律'},
      {value:'conflict',label:'模型分歧'},{value:'multi_turn',label:'延续当前心拍'},{value:'report',label:'证据报告'},
      {value:'budget',label:'预算约束'},{value:'trace',label:'轨迹追溯'}]} style={{width:'100%',marginBottom:8}}/>
      <Input.TextArea aria-label="自然语言任务" value={message} onChange={e=>setMessage(e.target.value)} rows={4} /><p>选择 LLM 或 Hybrid 模式时执行任务解析与证据报告。</p></div>
        <Space direction="vertical" className="agent-wide"><Button type="primary" size="large" block loading={busy} disabled={!beat} onClick={run}>开始分析</Button><Button block disabled={busy||!beat} onClick={compare}>同拍策略比较</Button>{busy&&task?.task_id?<Button block onClick={()=>post(`/api/agent/tasks/${task.task_id}/cancel`,{})}>取消分析</Button>:null}</Space>
        <details><summary>任务历史（{history.length}）</summary>{history.map(h=><Button key={h.task_id} type="link" onClick={()=>load(h.task_id,true)}>{h.beat} / {h.policy}</Button>)}</details>
      </aside>
      <section className="agent-canvas"><div className="agent-panel-heading"><div><h2>心电分析画布</h2><span>{wave?`记录 ${wave.record_id} · 定位样本 ${wave.annotation_sample} · 253 点`:'选择真实心拍并启动任务'}</span></div><Tag color="blue">离线滤波 / mV</Tag></div>
        <div className={`agent-wave ${busy?'is-running':''}`}><Chart label="Agent真实ECG波形" height={350} option={{animation:false,grid:{left:48,right:20,top:30,bottom:65},dataZoom:[{type:'inside'},{type:'slider',height:14,bottom:15}],xAxis:{type:'value',name:'s',splitLine:{lineStyle:{color:'#edf2f8'}}},yAxis:{type:'value',name:'mV',scale:true,splitLine:{lineStyle:{color:'#e4edf7'}}},series:[{type:'line',data:wave?.window_time_relative_seconds.map((x:number,i:number)=>[x,wave.filtered_amplitude_mv[i]])||[],showSymbol:false,lineStyle:{color:'#1672bf',width:2},markLine:{silent:true,symbol:'none',data:[{xAxis:0,label:{formatter:'目标心拍'}}]}}]}} /></div>
        <div className="agent-evidence-summary"><div><span>当前预测</span><strong>{state?.prediction!=null?'NSVF'[state.prediction]:'—'}</strong></div><div><span>预测熵</span><strong>{state?.entropy?.toFixed(3)??'—'}</strong></div><div><span>剩余预算</span><strong>{row?.remaining_budget?.toFixed(2)??budget.toFixed(2)}</strong></div><div><span>累计成本</span><strong>{row?.accumulated_cost?.toFixed(2)??'0.00'}</strong></div></div>
        <div className="agent-replay"><h3>决策轨迹回放</h3><Space wrap><Button disabled={!steps.length} onClick={()=>setCursor(Math.max(0,cursor-1))}>上一步</Button><Button disabled={!steps.length} onClick={()=>setPlaying(v=>!v)}>{playing?'暂停':'自动播放'}</Button><Button disabled={!steps.length} onClick={()=>setCursor(Math.min(steps.length-1,cursor+1))}>下一步</Button><Select aria-label="回放速度" value={speed} onChange={setSpeed} options={[.5,1,2].map(v=>({value:v,label:`${v}×`}))} /><span>{steps.length?cursor+1:0} / {steps.length} 步</span></Space><Slider aria-label="轨迹步骤" min={0} max={Math.max(0,steps.length-1)} value={cursor} onChange={setCursor} disabled={!steps.length} /></div>
        <div className="agent-path">{steps.map((s,i)=><button key={i} className={i===cursor?'selected':''} onClick={()=>setCursor(i)}><small>步骤 {i+1}</small>{labels[s.action_id]}<span>{s.accumulated_cost.toFixed(2)}</span></button>)}</div>
        <details className="agent-evidence" open><summary>已获取证据 · {Object.keys(evidence).length} 项</summary><div>{Object.entries(evidence).map(([name,values])=><article key={name} onClick={()=>setCursor(steps.findIndex(s=>s.action===name))}><b>{name}</b><p>{(values as (number|null)[]).map((v,i)=><span key={i}>{name==='ANALYZE_RR'?rrLabels[i]+': ':''}{v==null?'缺失':v.toFixed(4)} </span>)}</p></article>)}</div></details>
      </section>
      <aside className="agent-policy"><h2>强化学习决策</h2><p className="policy-caption">{q?'冻结权重的动作价值估计':'当前策略没有神经网络 Q 值'}</p>
        {q?<Chart label="实时动作Q值" height={350} option={{grid:{left:100,right:35,top:15,bottom:30},xAxis:{type:'value'},yAxis:{type:'category',inverse:true,data:labels},series:[{type:'bar',data:q.map((v:number,i:number)=>({value:v,itemStyle:{color:row.action_id===i?'#7654bd':row.action_mask[i]?'#8fadd3':'#e1e7ef'}})),label:{show:true,position:'right',formatter:(p:any)=>Number(p.value).toFixed(2)}}]}} />:<div className="agent-action-list">{actions.map((a,i)=><div key={a}><span>{labels[i]}</span><Tag color={row?.action_mask[i]?'cyan':'default'}>{row?.action_mask[i]?'可用':steps.length?'受前置条件/预算限制':'等待状态'}</Tag></div>)}</div>}
        {row?.quantiles?<Chart label="QR-DQN回报分布" height={220} option={{xAxis:{type:'value',name:'τ'},yAxis:{type:'value',name:'回报'},series:row.quantiles.map((z:number[],i:number)=>({type:'line',name:actions[i],showSymbol:false,data:z.map((v,j)=>[(j+.5)/z.length,v])}))}} />:null}
        <div className="agent-final"><h3>当前决策摘要</h3><p>{row?`执行 ${labels[row.action_id]}，累计成本 ${row.accumulated_cost.toFixed(2)}。`:'任务开始后显示决策。'}</p>{task?.report?<><Tag color={task.report.status==='accepted'?'cyan':'orange'}>{task.report.status==='accepted'?'接受分类':'主动拒识'}</Tag><strong>{task.report.prediction || '—'}</strong><p>{task.report.probabilities?.map((p:number,i:number)=>`${'NSVF'[i]} ${pct(p)}`).join(' / ')}</p></>:null}</div>
        <details><summary>实际事件（{events.length}）</summary>{events.map((e,i)=><p key={i}>{e.event_type} {e.action||''}</p>)}</details>
      </aside>
    </div>
    {comparisons.length?<section className="agent-comparison"><h2>同一心拍的策略路径</h2>{comparisons.map(c=><div key={c.task_id}><b>{c.policy_id}</b><span>{c.trajectory?.map((s:any)=>labels[s.action_id]).join(' → ')}</span><Tag>{c.report?.prediction||c.status}</Tag><span>成本 {c.report?.cost?.toFixed(2)} / {c.elapsed_ms?.toFixed(1)} ms</span></div>)}</section>:null}
    <AgentEvidence task={task} row={row} ig={ig} explain={explain} tau={tau} setTau={setTau}/><CompareLanes comparisons={comparisons}/>
    <p className="agent-footnote">{protocol==='legacy'?'原型开发协议：未校准':`正式 ${protocol.toUpperCase()} Fold ${fold}：独立患者温度校准`} · 历史 MIT-BIH 心拍 · 专家定位。实时轨迹展示实际工具耗时，训练奖励只存在于研究评估中。</p>
  </main>;
}
