from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from .common import ROOT, read, save


def reports(output):
    output=Path(output); evaluation=read(output/'evaluation.json',[])
    knowledge=read(output/'knowledge_groups.json',{}); candidates=read(output/'candidates.json',{})
    cfg=read(output/'config.json',{}); econ=read(output/'economics.json',{})
    groups=[r for r in evaluation if r['status']=='completed']
    rows=['|组别|模式|Accuracy|Macro-F1|V召回|拒识率|模型调用|模拟成本|','|---|---|---:|---:|---:|---:|---:|---:|']
    for r in groups:
        m=r['metrics']; rows.append('|'+ '|'.join([r['group'],r['mode'],*[f'{m[k]:.4f}' if m[k] is not None else 'NA' for k in ['accuracy','macro_f1','abnormal_recall','abstention_rate','model_calls','decision_cost']]])+'|')
    table='\n'.join(rows)
    active=sum(e['validation_status']=='active' for es in knowledge.values() for e in es)
    count=sum(len(es) for es in knowledge.values())
    common=f'本报告读取 `{output}` 的实际产物。配置：`config.json`；患者：`split_manifest.json`；代码：`provenance.json`。N/V离线辅助分类模拟，不是临床诊断。旧test.npz未读取；评价患者来自历史上已报告过的验证池，不能视为全新最终测试。\n\n'
    discovery='\n'.join(f'- {g}：{len(es)}条候选；真实API状态 {read(output/"discovery"/g/"status.json",{}).get("status","统计方法/未执行")}' for g,es in candidates.items())
    validation='\n'.join(f"- {e['experience_id']}：{e['validation_status']}；匹配干预 {e.get('validation_results',{}).get('matched_episodes','未验证')}；检查 {e.get('validation_results',{}).get('checks',{})}" for es in knowledge.values() for e in es)
    texts={
      'EXPERIENCE_DISCOVERY_REPORT.md':common+discovery+'\n\nLLM公开响应、工具查询和结果保存在discovery/*/events.jsonl；不保存私有思维链。通用知识组不提供历史数据。Token与费用缺失状态见各组status.json。',
      'EXPERIENCE_VALIDATION_REPORT.md':common+f'候选条目（含G9复用）：{count}；激活：{active}。\n\n'+validation+'\n\n相同心拍和种子配对，强制首次匹配动作后恢复冻结策略；整患者Bootstrap、患者配对置换、准确性假设Holm校正。最低支持和非劣效界值预先配置。拒绝项全部保留。验证仅6个患者组，统计功效有限。成本假设尚未做全家族同时校正，因此为探索性筛选。',
      'EXPERIENCE_REPRODUCIBILITY_REPORT.md':common+f"运行种子：{cfg.get('seeds')}。早/中/晚源DQN检查点与真实决策均保存。逐种子指标见evaluation.json。\n\n独立逐源种子LLM提取尚未运行；混合种子经验的跨种子验证不等于独立提取复现性。\n\n"+table,
      'EXPERIENCE_ABLATION_REPORT.md':common+'ablation.json记录同一冻结目标策略的off/on/random_action/delete。若无活跃经验，开关相同是有效负面结果，不能称为经验效用。\n\n'+table,
      'EXPERIENCE_TRANSFER_REPORT.md':common+'transfer.json记录未见患者、各患者指标、DQN/greedy目标策略、相对噪声0/0.05/0.15。噪声施加到真实波形后重跑LR/RF/CNN和原校准器。外部数据集尚未执行；S/F类未纳入本轮。',
      'EXPERIENCE_ECONOMICS_REPORT.md':common+'economics.json分别记录训练/验证秒、批量摊销模型延迟、回放延迟、存储字节、Token及模拟工具成本。缺CPU/GPU/存储/API价格时不虚构总费用或货币盈亏平衡。界面1/5/10/50/100 Agent复用为可调假设估算，标记模拟。\n\n'+json.dumps(econ.get('reuse_estimates',[]),ensure_ascii=False,indent=2),
      'EXPERIENCE_EXPERIMENT_SUMMARY.md':common+table+'\n\n未执行组：\n'+ '\n'.join(f"- {r['group']}: {r.get('reason')}" for r in evaluation if r['status']!='completed')+'\n\n候选未通过验证不能证明经验一定无效；本轮结果原样保留。',
      'EXPERIENCE_FINAL_ACCEPTANCE.md':common+f'已生成{len(groups)}组/模式评价；激活经验{active}条。\n\n'+ '\n'.join(f'{i}. {s}' for i,s in enumerate([
        '可复用经验：以knowledge_groups.json的独立验证为限，候选不等于成立。',
        '独立验证：已实现并实际运行；active满足探索性门槛，rejected全部保留。',
        '不同源Agent的相似经验：尚缺逐种子独立提取，不能下结论。',
        '新Agent决策效率：见zero_shot/few_shot的同策略配对结果，不预设改善。',
        '经验本身的作用：需结合G4/G5和关闭/随机动作/删除；证据不足时不宣称因果效用。',
        'RL是否优于随机：G7/G8等量采样，覆盖差异见source_sampling.json，小样本为探索性比较。',
        'LLM是否优于统计：G6和真实LLM组并列报告，不将格式差异当有效性。',
        '完整经济性：真实秒与模拟单位分开；缺单价时货币盈亏平衡未知。',
        '假设成立与否：按实际独立验证和配对区间判断，负面结果不删除。',
        '证据边界：开发患者、N/V、单数据集、重放环境；不证明原网络内部知识或临床效益。'],1))+'\n\n未完成科研验收：全新外部最终测试、完整外层患者验证、逐种子和阶段独立LLM发现、存储预算匹配压缩效用实验、阈值学习样本效率、完整货币成本与GPU能耗。以上不打勾。'
    }
    for name,body in texts.items():
        (output/name).write_text('# '+name.removesuffix('.md')+'\n\n'+body+'\n',encoding='utf-8')
    figures(output,output)


def figures(output,mirror):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    groups=[r for r in read(output/'evaluation.json',[]) if r['status']=='completed' and r['mode']=='zero_shot']
    figdir=mirror/'figures'; figdir.mkdir(exist_ok=True)
    fig,ax=plt.subplots(figsize=(6,4),layout='constrained')
    points=sorted([(r['metrics']['decision_cost'],r['metrics']['accuracy'],r['group']) for r in groups])
    frontier=[]; best=-1
    for cost,accuracy,name in points:
        ax.scatter(cost,accuracy,s=48,label=name); ax.annotate(name,(cost,accuracy),xytext=(4,4),textcoords='offset points')
        if accuracy>best: frontier.append((cost,accuracy));best=accuracy
    if frontier: ax.plot(*np.asarray(frontier).T,color='#147c87',linestyle='--',label='Accuracy-cost frontier')
    ax.set(xlabel='Simulated decision cost / beat',ylabel='Accuracy (all beats)',ylim=(0,1.04)); ax.grid(alpha=.2);ax.legend(fontsize=7)
    fig.savefig(figdir/'pareto.png',dpi=400); fig.savefig(figdir/'pareto.svg');plt.close(fig)
    fig,ax=plt.subplots(figsize=(6,4),layout='constrained')
    for p in sorted(output.glob('source_*.json')):
        data=read(p,{})
        if 'curve' not in data:continue
        ax.plot([v['interactions'] for v in data['curve']],[v['mean_training_return'] for v in data['curve']],label=p.stem)
    ax.set(xlabel='Environment interactions',ylabel='Mean training return (last 100 episodes)');ax.grid(alpha=.2);ax.legend(fontsize=7)
    fig.savefig(figdir/'learning.png',dpi=400);fig.savefig(figdir/'learning.svg');plt.close(fig)
