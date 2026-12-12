import React from 'react';
import { Alert, Table, Tabs, Tag } from 'antd';
import { Chart,useResource } from '@/components/Research';
export default function ResearchPanels(){
 const c=useResource<any>('/api/rl/policy-consistency'),r=useResource<any>('/api/rl/representation-analysis'),t=useResource<any>('/api/rl/transfer-results');
 const fmt=(v:any)=>typeof v==='number'?v.toFixed(4):'—';
 const consistency=c.data?.results||[],probes=r.data?.results||[],transfers=t.data?.results||[];
 return <section className="rl-reward"><h2>策略分析与泛化研究</h2><Tabs items={[
 {key:'consistency',label:'共同状态一致性',children:<><Tag>{c.data?.status||'Loading'}</Tag><p>相同可达证据状态上比较独立种子，统计单位为证据状态，患者数另行报告。</p><Table size="small" rowKey={(v:any)=>v.algorithm+v.seed_a+'-'+v.seed_b} dataSource={consistency} scroll={{x:900}} columns={[{title:'算法',dataIndex:'algorithm'},{title:'Seed A',dataIndex:'seed_a'},{title:'Seed B',dataIndex:'seed_b'},...['action_agreement','top3_overlap','js_divergence','q_rank_correlation'].map(k=>({title:k,dataIndex:k,render:fmt}))]}/></>},
 {key:'representation',label:'内部表示探针',children:<><Tag>{r.data?.status||'Loading'}</Tag><Alert type="info" title="当前模型是否分类错误" description="患者独立训练/测试，比较原始输入、随机网络和训练网络。可预测性只表示关联。"/><Chart label="内部表示线性探针AUC" height={300} option={{xAxis:{type:'category',data:probes.map((v:any)=>v.algorithm+' / '+v.features),axisLabel:{rotate:25,fontSize:10}},yAxis:{type:'value',name:'AUC',min:0,max:1},series:[{type:'bar',data:probes.map((v:any)=>v.auc),itemStyle:{color:'#7654bd'}}]}}/><Table size="small" rowKey={(v:any)=>v.algorithm+v.features} dataSource={probes} pagination={false} columns={[{title:'算法',dataIndex:'algorithm'},{title:'输入',dataIndex:'features'},{title:'AUC',dataIndex:'auc',render:fmt},{title:'Balanced accuracy',dataIndex:'balanced_accuracy',render:fmt}]}/></>},
 {key:'transfer',label:'真实信号扰动',children:<><Tag>{t.data?.status||'Loading'}</Tag><p>冻结策略，对实际信号扰动后重新计算专业工具。外部和few-shot尚待执行。</p><Table size="small" rowKey={(v:any)=>v.condition+v.policy} dataSource={transfers} scroll={{x:900}} columns={[{title:'扰动',dataIndex:'condition'},{title:'策略',dataIndex:'policy'},...['macro_f1','coverage','selective_risk','average_cost'].map(k=>({title:k,render:(_:any,v:any)=>fmt(v.metrics[k])}))]}/></>}
 ]}/></section>;
}
