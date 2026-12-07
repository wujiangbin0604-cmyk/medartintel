import FormalResearch from '@/components/FormalResearch';
import React, { useState } from 'react';
import { Alert, Empty, Select, Space, Table, Tag } from 'antd';
import { Link } from '@umijs/max';
import { Chart, useResource, ResourceState } from '@/components/Research';
import '../agent/index.less';
import '../rl-lab/index.less';
const format=(v:any)=>typeof v==='number'?v.toFixed(4):'—';
export default function AgentLab(){
 const resource=useResource<any>('/api/rl/experiments'),transition=useResource<any>('/api/rl/transition-matrix');
 const [selected,setSelected]=useState('');
 if(!resource.data)return <ResourceState {...resource}/>;
 const all=resource.data.experiments,experiment=all.find((e:any)=>e.experiment_id===selected)||all[all.length-1];
 const rows=experiment?.methods||[],m=transition.data;
 return <main className="v7-agent"><header className="agent-top"><div><span className="agent-version">MedArtIntel V7 / Evidence</span><h1>Agent Research Lab</h1><p>比较分类可靠性与证据获取成本，保留实验来源。</p></div><Space><Link to="/agent">心电 Agent</Link><Link to="/rl-lab">训练实验室</Link></Space></header>
 <FormalResearch/>
 <Space style={{marginBottom:20}}><Select aria-label="研究实验" placeholder="选择已保存实验" style={{width:220}} value={experiment?.experiment_id} onChange={setSelected} options={all.map((e:any)=>({value:e.experiment_id,label:e.experiment_id}))}/><Tag color={experiment?.status==='Completed'?'cyan':'purple'}>{experiment?.status||'Planned'}</Tag></Space>
 <Alert type="info" title="回顾性可行性协议" description="固定基础模型第0折；4个策略训练患者、1个验证、1个校准、2个最终评估患者。分类指标仅针对已接受样本，拒识单独报告。"/>
 {!rows.length?<Empty description="实验尚未完成，训练结束后加载真实产物。"/>:<><section className="rl-reward"><h2>方法与成本总表</h2><Table rowKey={(r:any)=>r.method+'-'+r.seed} size="small" scroll={{x:1500}} dataSource={rows} pagination={{pageSize:10}} columns={[{title:'Method',dataIndex:'method',fixed:'left',width:210},{title:'Seed',dataIndex:'seed',width:65},...['macro_f1','balanced_accuracy','coverage','selective_risk','aurc_accepted','ece_accepted','correct_acceptance','incorrect_acceptance','average_tool_calls','average_cost','average_estimated_tool_latency_ms','average_reward'].map(key=>({title:key,dataIndex:key,render:format,width:130}))]}/><details><summary>实验协议与来源</summary><pre style={{whiteSpace:'pre-wrap',fontSize:12}}>{JSON.stringify(experiment.protocol,null,2)}</pre></details></section>
 <div className="rl-chart-pair rl-reward"><Chart label="分类表现与工具成本" height={350} option={{legend:{type:'scroll'},xAxis:{type:'value',name:'工具成本'},yAxis:{type:'value',name:'接受样本 Macro-F1',min:0,max:1},series:rows.filter((r:any)=>r.macro_f1!=null).map((r:any)=>({name:r.method+' / '+(r.seed??'fixed'),type:'scatter',symbolSize:11,data:[[r.average_cost,r.macro_f1]]}))}}/><Chart label="真实风险覆盖率曲线" height={350} option={{legend:{type:'scroll'},xAxis:{type:'value',name:'全任务覆盖率',min:0,max:1},yAxis:{type:'value',name:'选择风险',min:0,max:1},series:rows.slice(0,12).map((r:any)=>({name:r.method+' / '+(r.seed??'fixed'),type:'line',showSymbol:false,data:r.risk_coverage}))}}/></div></>}
 {m?<section className="rl-reward"><h2>实际动作转移矩阵</h2><p>{m.scope}</p><Chart label="策略动作转移热图" height={420} option={{grid:{left:140,bottom:120,right:80},xAxis:{type:'category',data:m.actions,axisLabel:{rotate:45,fontSize:10}},yAxis:{type:'category',data:m.actions,axisLabel:{fontSize:10}},visualMap:{min:0,max:1,calculable:true,orient:'vertical',right:0},series:[{type:'heatmap',data:m.probabilities.flatMap((r:number[],i:number)=>r.map((v,j)=>[j,i,v])),label:{show:true,formatter:(p:any)=>p.value[2].toFixed(2)}}]}}/></section>:null}
 <section className="rl-reward"><h2>尚待执行的研究</h2><Space wrap>{(experiment?.planned||['正式多种子训练','奖励敏感性','表示探针','定向干预','外部迁移']).map((s:string)=><Tag key={s}>Planned / {s}</Tag>)}</Space></section></main>;
}
