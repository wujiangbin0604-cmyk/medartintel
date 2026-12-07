import FormalResearch from '@/components/FormalResearch';
import React, { useEffect, useState } from 'react';
import { Alert, Button, Form, InputNumber, Select, Space, Tag } from 'antd';
import { Link } from '@umijs/max';
import { Chart } from '@/components/Research';
import { request } from '@/services/api';
import '../agent/index.less';
import './index.less';
import ResearchPanels from './ResearchPanels';

export default function RLLab(){
 const [runs,setRuns]=useState<any[]>([]),[selected,setSelected]=useState(''),[error,setError]=useState('');
 const [job,setJob]=useState<any>(),[enabled,setEnabled]=useState(false),[form]=Form.useForm();
 const [correct,setCorrect]=useState(1),[incorrect,setIncorrect]=useState(2),[abstention,setAbstention]=useState(.3),[cost,setCost]=useState(1);
 const refresh=()=>Promise.all([request<any>('/api/rl/history'),request<any>('/api/rl/policies')]).then(([h,p])=>{setRuns(h.runs);setEnabled(p.training_enabled);setSelected(s=>s||h.runs[0]?.run_id||'');}).catch(e=>setError(e.message));
 useEffect(()=>{refresh();const t=window.setInterval(refresh,10000);return()=>window.clearInterval(t);},[]);
 useEffect(()=>{if(!job?.run_id||!['Queued','Running'].includes(job.status))return;const es=new EventSource('/api/rl/training/'+job.run_id+'/events');es.onmessage=e=>{const data=JSON.parse(e.data);if(data.event_type==='training_finished'){setJob((j:any)=>({...j,status:data.status}));es.close();}refresh();};es.onerror=()=>es.close();return()=>es.close();},[job?.run_id,job?.status]);
 const start=async(v:any)=>{try{const r=await request<any>('/api/rl/training',{method:'POST',body:JSON.stringify({...v,cost_lambda:cost,incorrect,abstention,correct})});setJob(r);setSelected(r.run_id);}catch(e){setError((e as Error).message);}};
 const control=async(op:string)=>{try{setJob(await request<any>('/api/rl/training/'+job.run_id+'/'+op,{method:'POST',body:'{}'}));}catch(e){setError((e as Error).message);}};
 const current=runs.find(r=>r.run_id===selected),history=current?.history||[];
 const chart=(label:string,keys:string[],validation=false)=><Chart label={label} height={280} option={{legend:{data:keys},xAxis:{type:'value',name:'Steps'},yAxis:{type:'value'},series:keys.map((key,i)=>({name:key,type:'line',showSymbol:false,lineStyle:{color:['#7654bd','#27a392','#1672bf'][i]},data:history.map((r:any)=>[r.step,validation?r.validation[key]:r[key]])}))}}/>;
 return <main className="v7-agent"><header className="agent-top"><div><span className="agent-version">MedArtIntel V7 / Research</span><h1>Reinforcement Learning Lab</h1><p>从真实交互经验中，观察策略如何演化。</p></div><Space><Link to="/agent">心电 Agent</Link><Link to="/agent-lab">研究结果</Link></Space></header>
 {error?<Alert type="error" title={error} closable onClose={()=>setError('')} />:null}
 <FormalResearch/>
 <div className="rl-layout"><section className="rl-control"><h2>训练控制台</h2><Tag color={enabled?'cyan':'default'}>{enabled?'研究主机训练已启用':'训练入口未启用'}</Tag><Form form={form} layout="vertical" onFinish={start} initialValues={{algorithm:'double_dqn',seed:42,steps:25000,learning_rate:.0003,batch_size:128,buffer_size:100000,gamma:.99,budget:.5,quantiles:50}}>
 <Form.Item name="algorithm" label="算法"><Select options={['dqn','double_dqn','dueling_double_dqn','qr_dqn'].map(v=>({value:v,label:v}))}/></Form.Item>
 {[['seed','随机种子',0,2147483647,1],['steps','训练步数',2000,500000,1000],['learning_rate','学习率',.000001,.1,.0001],['batch_size','Batch Size',8,512,8],['buffer_size','Replay Buffer',512,100000,1000],['gamma','Gamma',0,1,.01],['budget','工具预算',.02,2,.05]].map(([name,label,min,max,step])=><Form.Item key={String(name)} name={name} label={String(label)}><InputNumber aria-label={String(label)} min={Number(min)} max={Number(max)} step={Number(step)} style={{width:'100%'}}/></Form.Item>)}
 <Form.Item name="quantiles" label="QR 分位数"><Select options={[50,100,200].map(value=>({value,label:String(value)}))}/></Form.Item><Button htmlType="submit" type="primary" block disabled={!enabled||job?.status==='Queued'||job?.status==='Running'}>创建训练任务</Button></Form>
 {job?<><p>任务 {job.run_id} · {job.status}</p><Space wrap><Button onClick={()=>control('pause')}>暂停</Button><Button onClick={()=>control('resume')}>继续</Button><Button danger onClick={()=>control('cancel')}>取消</Button></Space></>:null}
 <p className="agent-footnote">仅使用策略训练患者采样；验证效用选择 checkpoint。</p></section>
 <section className="rl-curves"><div className="agent-panel-heading"><h2>真实训练曲线</h2><Select aria-label="训练记录" style={{minWidth:240,maxWidth:'100%'}} value={selected||undefined} onChange={setSelected} options={runs.map(r=>({value:r.run_id,label:r.run_id}))}/></div>
 {!history.length?<Alert type="info" title="暂无训练历史" description="完成训练后加载实际 history.json。"/>:null}
 {chart('Episode Reward',['episode_reward'])}<div className="rl-chart-pair">{chart('Q Loss',['q_loss'])}{chart('覆盖率与选择风险',['coverage','selective_risk'],true)}</div><div className="rl-chart-pair">{chart('验证MacroF1与成本',['macro_f1','average_cost'],true)}{chart('Epsilon',['epsilon'])}</div>
 {current?<Button onClick={()=>{const url=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:'application/json'}));const a=document.createElement('a');a.href=url;a.download=selected+'.json';a.click();URL.revokeObjectURL(url);}}>下载原始曲线 JSON</Button>:null}</section></div>
 <section className="rl-reward"><h2>奖励函数实验器</h2><p>路径 LR → RR → Fusion → 终止，工具成本 0.17；理论累计奖励，参数用于新训练任务。</p><Space wrap>{[['正确收益',correct,setCorrect],['错误惩罚',incorrect,setIncorrect],['拒识成本',abstention,setAbstention],['成本系数 λ',cost,setCost]].map(([label,value,set])=><label key={String(label)}>{String(label)} <InputNumber aria-label={String(label)} min={0} max={10} step={.1} value={Number(value)} onChange={v=>(set as (n:number)=>void)(Number(v)||0)}/></label>)}</Space><div className="rl-reward-results"><span>正确接受 <b>{(correct-.17*cost).toFixed(3)}</b></span><span>错误接受 <b>{(-incorrect-.17*cost).toFixed(3)}</b></span><span>主动拒识 <b>{(-abstention-.17*cost).toFixed(3)}</b></span></div></section><ResearchPanels/></main>;
}
