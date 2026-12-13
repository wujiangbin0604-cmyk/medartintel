"""Additional research schematics and a forest plot from frozen patient statistics."""
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch,FancyArrowPatch
import json,csv,hashlib
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'paper/v7/figures';OUT.mkdir(parents=True,exist_ok=True)
SOURCE=Path('D:/ECG-Experience-Runs/github_main_f7e38a9_20261210/results/rl_agent/formal_summary/patient_statistics.json')
plt.rcParams.update({'font.family':'SimSun','axes.unicode_minus':False,'font.size':12,'svg.fonttype':'none','savefig.facecolor':'white'})
catalog=[]
def flow(name,title,labels,edges,subtitle,cols=3):
    n=len(labels);rows=(n+cols-1)//cols
    fig,ax=plt.subplots(figsize=(12,2.6*rows+.8));ax.set(xlim=(0,cols*3.6),ylim=(0,rows*2.5));ax.axis('off')
    centers=[]
    for i,(head,desc) in enumerate(labels):
        x=(i%cols)*3.6+.2;y=(rows-1-i//cols)*2.5+.65
        centers.append((x+1.5,y+.62))
        box=FancyBboxPatch((x,y),3,1.32,boxstyle='round,pad=.10,rounding_size=.06',facecolor='#f1f5f6',edgecolor='#416274',linewidth=1.3);ax.add_patch(box)
        ax.text(x+1.5,y+.96,head,ha='center',va='center',fontsize=18)
        ax.text(x+1.5,y+.40,desc,ha='center',va='center',fontsize=16,linespacing=1.4)
    for a,b in edges:
        xa,ya=centers[a];xb,yb=centers[b];dx=xb-xa;dy=yb-ya
        if abs(dy)<1 and abs(dx)>4:
            pa=(xa,ya-.77);pb=(xb,yb-.77);mid=ya-1.0
            ax.plot([pa[0],pa[0],pb[0]],[pa[1],mid,mid],color='#476474',linewidth=1.2)
            ax.add_patch(FancyArrowPatch((pb[0],mid),pb,arrowstyle='-|>',mutation_scale=13,linewidth=1.2,color='#476474'))
            continue
        if abs(dy)>1 and abs(dx)>1:
            pa=(xa,ya+(.77 if dy>0 else -.77));pb=(xb,yb+(-.77 if dy>0 else .77));mid=(pa[1]+pb[1])/2
            ax.plot([pa[0],pa[0],pb[0]],[pa[1],mid,mid],color='#476474',linewidth=1.2)
            ax.add_patch(FancyArrowPatch((pb[0],mid),pb,arrowstyle='-|>',mutation_scale=13,linewidth=1.2,color='#476474'))
            continue
        if abs(dx)>abs(dy):pa=(xa+1.62*(1 if dx>0 else -1),ya);pb=(xb-1.62*(1 if dx>0 else -1),yb)
        else:pa=(xa,ya+.77*(1 if dy>0 else -1));pb=(xb,yb-.77*(1 if dy>0 else -1))
        ax.add_patch(FancyArrowPatch(pa,pb,arrowstyle='-|>',mutation_scale=13,linewidth=1.2,color='#476474',connectionstyle='arc3,rad=0'))
    fig.suptitle(title,fontsize=21,y=.99);fig.text(.5,.02,subtitle,ha='center',fontsize=13)
    fig.tight_layout(rect=(0,.055,1,.95))
    for suffix in ['png','svg']:fig.savefig(OUT/f'{name}.{suffix}',dpi=300,bbox_inches='tight')
    plt.close(fig);catalog.append({'name':name,'kind':'schematic','title':title,'source':'Research design and implementation, not an empirical observation','png':f'{name}.png','svg':f'{name}.svg'})

def main():
    flow('research_route','心电智能分析的统一研究路线',[
        ('信息与表征','波形形态 / 历史RR\n患者独立输入'),('分类与可靠性','类别差异 / 校准\n覆盖率与选择性风险'),('自主证据获取','状态 / 合法工具 / 成本\n有限预算中的序贯决策'),
        ('策略知识分析','探针 / 干预 / 稳定性\n跨患者与队列迁移'),('LLM协同与经验','任务解析 / 事实组织\n候选经验独立验证'),('可复现研究载体','冻结工件 / 患者统计\n平台追溯与可视化')],[(0,1),(1,2),(2,4),(4,3),(3,5)],'示意图；实证结论分别由分类、RL、协同与经验研究的独立协议支持。')
    flow('rq_relationship','四个递进科学问题与证据单位',[
        ('RQ1 跨患者分类','波形—节律互补\n患者、类别与OOF预测'),('RQ2 可靠性','接受风险—覆盖率\n校准患者与外层患者隔离'),('RQ3 预算决策','任务效用—信息成本\n同患者配对并内平均种子'),('RQ4 可复用知识','存在性—复现性—泛化性\n探针、干预、迁移与验证')],[(0,1),(1,2),(2,3)],'示意图；预测成绩、工具工作流和稳定经验是不同的评价对象。',cols=2)
    flow('patient_protocol','患者隔离与嵌套证据构建',[
        ('原始数据库','48条记录 → 44条非起搏记录\n43个患者组'),('历史固定划分','31训练 / 6验证 / 6测试\n历史结果单独报告'),('后续开发池','37患者 / 86,286心拍\n原测试患者不参与选型'),('外层患者互斥','5外层\n每个患者仅归一个外层'),('训练侧模型与阈值','内层交叉拟合 / 校准\n早停与选择均限训练侧'),('外层策略评价','冻结感知与动作策略\n种子先在患者内平均')],[(0,1),(1,2),(2,3),(3,4),(4,5)],'示意图；节律融合独立早停/校准设计与RL三内层设计在各自实验协议中分别定义。')
    flow('decision_environment','预算约束下的心电证据获取环境',[
        ('部分可见状态','已获模型输出 / RR / 质量\n工具掩码与剩余预算'),('动作选择','规则 / 监督效用 / DQN\nDouble DQN / QR-DQN'),('确定性ECG工具','分类器 / 节律分析\n形态、质量与证据融合'),('终止与拒识','接受分类或ABSTAIN\n按实际终止语义结算'),('状态更新','追加真实工具结果\n扣除成本并更新合法集合'),('奖励与评价','正确性 / 漏检 / 拒识\n工具成本与患者等权效用')],[(0,1),(1,2),(2,4),(4,0),(1,3),(3,5)],'示意图；标签只参与训练回报和离线评价，不作为推理状态的输入。')
    flow('knowledge_framework','策略经验的存在性、复现性与泛化性',[
        ('存在性','表示探针与行为关联\n增量预测 / 合理对照'),('复现性','跨种子与跨外层\n预声明稳定性标准'),('泛化性','干预、患者与队列迁移\n成本环境与新策略'),('LLM候选经验','轨迹 → 条件 → 规则\n保留来源与证据支持'),('患者独立验证','非劣 / 效用 / 显著性\n逐患者统计与多重校正'),('目标Agent复用','冻结与有限训练对照\n效果、成本与学习效率')],[(0,1),(1,2),(3,4),(4,5),(2,5)],'示意图；框架不预设经验有效，0激活与稳定性门槛未通过按实证结果解释。')
    flow('llm_rl_workflow','LLM与强化学习的三种协同职责',[
        ('LLM自主选择','LLM理解任务\n按合法动作选择工具'),('RL建议与LLM选择','冻结RL提供实际Q值建议\nLLM仍负责最终动作'),('Hybrid冻结RL执行','LLM解析任务和组织报告\nRL决定动作序列'),('公共工具与证据','同拍、同成本、同预算\nECG计算与事实注册'),('报告校验','Schema / 数值 / 引用\n任务完成与分类分开'),('全程共享预算','请求 / Token / 时间\n每次请求及重试前检查')],[(0,3),(1,3),(2,3),(3,4)],'示意图；策略建议是决策信息，不自动成为医学结论；三种模式不混合计算实验分母。')
    flow('fact_registry','从工具计算到科研报告的事实追溯',[
        ('工具成功结果','sample_id / task_id\n原始数值、类别与单位'),('Evidence Registry','evidence_id / source_tool\n工具轨迹与任务归属'),('Fact Registry','fact_id / field / value\n类型、单位和真实来源'),('LLM组织报告','选择已有证据与事实\n输出严格ReportSchema'),('确定性复核','事实存在 / 同任务\n数值及单位匹配'),('分阶段研究输出','分类 / 报告 / 任务要求\n失败阶段与分母保留')],[(0,1),(1,2),(2,3),(3,4),(4,5)],'示意图；LLM不生成替代工具计算的医学数值。')
    flow('platform_architecture','研究方法在MedArtIntel平台中的实现',[
        ('数据与冻结工件','WFDB / 患者分区\n模型、预测与统计'),('专业计算层','预处理 / 六个原模型\nRR融合与留出模型'),('研究决策层','RL环境与冻结策略\n校准、成本与风险'),('服务与会话层','FastAPI / 任务状态\n证据、预算与追溯'),('科研交互层','ECG / Rhythm / RL Lab\nAgent Lab与Agent工作台'),('经验研究模块','轨迹、候选与独立验证\n本地Experience Lab')],[(0,1),(1,2),(2,3),(3,4),(3,5)],'示意图；既有公开平台与本地经验研究模块的版本范围分别记录。')
    rows=json.loads(SOURCE.read_text(encoding='utf-8'))['comparisons']
    picked=[r for r in rows if r['protocol']=='nsvf' and r['method'] in ['M_dqn','M_double_dqn','M_qr_dqn'] and r['reference'] in ['B04_Fusion','B09_Greedy']]
    with (OUT/'patient_utility_forest.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['method','reference','patients','mean_difference','ci_low','ci_high','holm_p']);writer.writeheader()
        for r in picked:writer.writerow({'method':r['method'],'reference':r['reference'],'patients':r['patients'],'mean_difference':r['mean_difference'],'ci_low':r['ci95'][0],'ci_high':r['ci95'][1],'holm_p':r['holm_adjusted_p']})
    fig,ax=plt.subplots(figsize=(10,5.5));names={'M_dqn':'DQN','M_double_dqn':'Double DQN','M_qr_dqn':'QR-DQN','B04_Fusion':'Fusion','B09_Greedy':'Greedy'}
    for i,r in enumerate(picked):
        low,high=r['ci95'];mean=r['mean_difference'];color='#326780' if r['reference']=='B09_Greedy' else '#95624f'
        ax.errorbar(mean,i,xerr=[[mean-low],[high-mean]],fmt='o',capsize=4,color=color)
        ax.text(.79,i,f"Holm p={r['holm_adjusted_p']:.4f}",va='center',fontsize=13)
    ax.set_yticks(range(len(picked)),[names[r['method']]+' - '+names[r['reference']] for r in picked]);ax.axvline(0,color='#777777',linestyle='--',linewidth=1)
    ax.set_xlabel('患者等权任务效用差值（95%患者bootstrap置信区间）',fontsize=14);ax.set_xlim(-.65,1.18);ax.invert_yaxis();ax.grid(axis='x',alpha=.2)
    ax.tick_params(labelsize=14)
    fig.suptitle('NSVF患者配对效用差异',fontsize=18);fig.text(.5,.025,'37个患者；种子先在患者内平均；60项统一Holm校正；区间不含完整种子不确定性。',ha='center',fontsize=12)
    fig.tight_layout(rect=(0,.06,1,.94))
    for suffix in ['png','svg']:fig.savefig(OUT/f'patient_utility_forest.{suffix}',dpi=300,bbox_inches='tight')
    plt.close(fig)
    catalog.append({'name':'patient_utility_forest','kind':'data','title':'NSVF患者配对效用差异','source':str(SOURCE),'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),'png':'patient_utility_forest.png','svg':'patient_utility_forest.svg','csv':'patient_utility_forest.csv','patients':37,'comparisons_family':60})
    (OUT/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    print(f'Generated {len(catalog)} figures with SVG companions.')
if __name__=='__main__':main()
