import React,{useEffect,useState} from 'react';
import {Button,Select,Slider,Space,Tag} from 'antd';
import {Chart} from '@/components/Research';
import type { ReportSchema, TaskCompletion } from '@/types/agentContracts';

export function AgentEvidence({task,row,ig,explain,tau,setTau}:any){
 const z=row?.quantiles,report=task?.report;
 const summary: (ReportSchema & { rendered_claims?: any[]; provider?: any }) | undefined=report?.llm_summary || report?.structured_report;
 const completion: TaskCompletion | undefined=task?.completion;
 const cvar=(values:number[])=>{const count=tau*values.length;return values.reduce((s,v,i)=>s+v*Math.max(0,Math.min(1,count-i)),0)/count;};
 return <section className="agent-comparison"><h2>证据解释与研究报告</h2>
  {completion?<Space wrap><Tag color={completion.classification_completed?"green":"default"}>分类{completion.classification_completed?"完成":"待完成"}</Tag><Tag color={completion.report_completed?"green":"orange"}>报告{completion.report_completed?"完成":"待完成"}</Tag><Tag color={completion.task_requirement_met?"green":"orange"}>任务要求{completion.task_requirement_met?"已满足":"未满足"}</Tag></Space>:null}
  <Space wrap><Button disabled={!report?.evidence?.RUN_CNN} onClick={explain}>计算已获取 CNN 的 IG</Button><Tag>32步积分 · 固定实际模型 · 非因果解释</Tag></Space>
  {ig?<><Chart label="真实CNN积分梯度热图" height={180} option={{grid:{left:35,right:20,bottom:55,top:20},xAxis:{type:'category',data:ig.integrated_gradients.map((_:number,i:number)=>i),axisLabel:{interval:35}},yAxis:{type:'category',data:['IG']},visualMap:{min:-Math.max(...ig.integrated_gradients.map(Math.abs)),max:Math.max(...ig.integrated_gradients.map(Math.abs)),orient:'horizontal',left:'center',bottom:0,inRange:{color:['#2563eb','#ffffff','#d97706']}},series:[{type:'heatmap',data:ig.integrated_gradients.map((v:number,i:number)=>[i,0,v])}]}}/><p>目标 {ig.target_class} · 完备性残差 {ig.completeness_residual.toExponential(3)}</p></>:null}
  {z?<><Space><span>回报分布下尾 CVaR</span><Select aria-label="CVaR显示参数" value={tau} onChange={setTau} options={[.1,.2,.5,1].map(value=>({value,label:`τ=${value}`}))}/></Space><Chart label="各动作真实分位估计CVaR" height={240} option={{xAxis:{type:'category',data:['CNN','RF','LR','RR','Fusion','Quality','Morph','Accept','Abstain'],axisLabel:{rotate:25}},yAxis:{type:'value',name:'CVaR估计'},series:[{type:'bar',data:z.map(cvar)}]}}/></>:null}
  {report?<><p>策略 {report.policy_id} · 工具成本 {report.cost.toFixed(3)} / 预算 {report.budget.toFixed(3)} · 端到端 {task.end_to_end_ms?.toFixed(1)??'计算中'} ms</p>{report.analysis_scope?.unmet_tools?.length?<p>未获取的指定证据：{report.analysis_scope.unmet_tools.join(' / ')}；{report.analysis_scope.feasible?'本次策略未完成获取。':'剩余预算或工具可用性不足。'}</p>:null}<p>{report.interpretation}</p><p>分类概率：{report.classes?.map((name:string,i:number)=>`${name} ${(report.probabilities?.[i]*100).toFixed(2)}%`).join(' / ')}</p>{summary?<><h3>{report.llm_summary ? "LLM 证据摘要" : "工具证据摘要"}</h3><p>{summary.summary}</p><Space wrap>{(summary.rendered_claims || summary.claims).map((claim:any)=><Tag key={claim.fact_id || claim.evidence_id}>{claim.field || claim.evidence_id} = {claim.display || claim.value}</Tag>)}</Space><p hidden={!summary.provider}>输入Token {summary.provider?.usage?.prompt_tokens} · 输出Token {summary.provider?.usage?.completion_tokens} · API延迟 {summary.provider?.latency_ms?.toFixed(0)} ms · 峰值价估算 ${summary.provider?.peak_price_estimate_usd?.toFixed(6)??'未知'}</p></>:null}<details><summary>完整报告与模型版本</summary><pre style={{whiteSpace:'pre-wrap',maxHeight:300,overflow:'auto'}}>{JSON.stringify(report,null,2)}</pre></details></>:<p>完成实际分析后显示对应证据与报告。</p>}
 </section>;
}

export function CompareLanes({comparisons}:any){
 const [step,setStep]=useState(0),[playing,setPlaying]=useState(false),[speed,setSpeed]=useState(1);
 const maximum=Math.max(0,...comparisons.map((c:any)=>(c.trajectory?.length||1)-1));
 useEffect(()=>{if(!playing)return;const t=window.setInterval(()=>setStep(i=>{if(i>=maximum){setPlaying(false);return i;}return i+1;}),1000/speed);return()=>clearInterval(t);},[playing,speed,maximum]);
 if(!comparisons.length)return null;
 return <section className="agent-comparison"><h2>同拍多策略同步回放</h2><p>显示本协议当前已完成的策略；每条泳道来自独立的真实工具执行。</p><Space wrap><Button onClick={()=>setStep(Math.max(0,step-1))}>比较上一步</Button><Button onClick={()=>setPlaying(v=>!v)}>{playing?'暂停比较':'同步播放'}</Button><Button onClick={()=>setStep(Math.min(maximum,step+1))}>比较下一步</Button><Select aria-label="同步比较速度" value={speed} onChange={setSpeed} options={[.5,1,2].map(value=>({value,label:`${value}×`}))}/></Space><Slider aria-label="同步比较时间轴" min={0} max={maximum} value={step} onChange={setStep}/>
 {comparisons.map((c:any)=>{const row=c.trajectory?.[Math.min(step,c.trajectory.length-1)];return <article key={c.task_id} style={{borderTop:'1px solid #e2e8f0',padding:'16px 0'}}><b>{c.policy_id}</b><div className="agent-path">{c.trajectory?.map((s:any,i:number)=><button key={i} className={i===Math.min(step,c.trajectory.length-1)?'selected':''} onClick={()=>setStep(i)}>{s.action}<span>{s.tool_elapsed_ms?.toFixed(1)} ms</span></button>)}</div><Space wrap><Tag>{c.report?.prediction||c.status}</Tag><span>当前成本 {row?.accumulated_cost?.toFixed(3)}</span><span>预算余额 {row?.remaining_budget?.toFixed(3)}</span><span>当前预测 {row?.state_summary?.prediction!=null?'NSVF'[row.state_summary.prediction]:'—'}</span></Space></article>;})}
 </section>;
}
