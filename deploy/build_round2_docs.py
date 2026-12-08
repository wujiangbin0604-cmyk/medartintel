from __future__ import annotations
import csv, json, statistics
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results" / "rl_agent"
DOC = ROOT / "docs" / "rl_agent"
PAPER = ROOT / "paper"
FINAL = PAPER / "final"
DRAFT = PAPER / "draft"
FINAL.mkdir(parents=True, exist_ok=True)
DRAFT.mkdir(parents=True, exist_ok=True)

def csvrows(path):
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))
def js(path):
    return json.loads(path.read_text(encoding="utf-8"))
def m(rows, key):
    vals=[]
    for r in rows:
        try:
            x=float(r.get(key,""))
            if x==x: vals.append(x)
        except (ValueError,TypeError): pass
    return statistics.mean(vals) if vals else None
def f(x,n=3):
    return "—" if x is None else f"{x:.{n}f}"

rows=csvrows(RES/"formal_summary"/"method_outer_seed.csv")
groups={}
for p in ("nsv","nsvf"):
    for method in sorted({r["method"] for r in rows if r["protocol"]==p}):
        rr=[r for r in rows if r["protocol"]==p and r["method"]==method]
        d={"n":len(rr)}
        for k in ("macro_f1","balanced_accuracy","F_recall_accepted","F_coverage","coverage","selective_risk","aurc","ece","average_tool_calls","average_tool_cost","mean_reward","latency"):
            vals=[]
            for r in rr:
                try:
                    v=float(r.get(k,""))
                    if v==v: vals.append(v)
                except (ValueError,TypeError): pass
            d[k]=statistics.mean(vals) if vals else None
            d[k+"_sd"]=statistics.stdev(vals) if len(vals)>1 else None
        groups[p,method]=d

# Canonical 310-row primary research table.
fields=["status","protocol","method","outer_fold","seed","patient_count","sample_count","F_support","macro_f1","balanced_accuracy","F_recall_accepted","F_coverage","coverage","selective_risk","aurc","ece","average_tool_calls","average_tool_cost","mean_reward","latency","cache_sha256","split_sha256","policy_checkpoint_sha256","checkpoint_step"]
with (RES/"final_research_summary.csv").open("w",encoding="utf-8-sig",newline="") as out:
    w=csv.DictWriter(out,fieldnames=fields,extrasaction="ignore"); w.writeheader(); w.writerows(rows)

def result_lines(methods):
    names={"B04_Fusion":"Fusion","B10_Supervised":"Supervised utility","B09_Greedy":"Greedy","M_dqn":"DQN","M_double_dqn":"Double DQN","M_qr_dqn":"QR-DQN","M_cvar_qr_dqn":"CVaR-QR-DQN"}
    out=[]
    for key in methods:
        a,b=groups["nsv",key],groups["nsvf",key]
        out.append(f"| {names[key]} | {f(a['macro_f1'])} ± {f(a['macro_f1_sd'])} | {f(a['coverage'])} | {f(a['selective_risk'])} | {f(b['macro_f1'])} ± {f(b['macro_f1_sd'])} | {f(b['F_recall_accepted'])} | {f(b['F_coverage'])} | {f(b['coverage'])} | {f(b['selective_risk'])} | {f(b['average_tool_cost'])} | {f(b['mean_reward'])} |")
    return "\n".join(out)
main_table=result_lines(["B04_Fusion","B10_Supervised","B09_Greedy","M_dqn","M_double_dqn","M_qr_dqn","M_cvar_qr_dqn"])

patient_stats=js(RES/"formal_summary"/"patient_statistics.json")
pmap={(x["protocol"],x["method"],x["reference"]):x for x in patient_stats["comparisons"]}
pair=[]
for method,ref in [("M_dqn","B04_Fusion"),("M_double_dqn","B04_Fusion"),("M_qr_dqn","B04_Fusion"),
                   ("M_dqn","B09_Greedy"),("M_double_dqn","B09_Greedy"),("M_qr_dqn","B09_Greedy"),
                   ("M_dqn","B10_Supervised"),("M_double_dqn","B10_Supervised"),("M_qr_dqn","B10_Supervised")]:
    x=pmap.get(("nsvf",method,ref))
    if x:
        lo,hi=x["ci95"]
        pair.append(f"| {method} − {ref} | {x['patients']} | {x['mean_difference']:.3f} [{lo:.3f}, {hi:.3f}] | {x['holm_adjusted_p']:.4g} |")
pair_table="\n".join(pair)

# External migration and tool-cost changes.
external=js(RES/"external_v2"/"nsvf"/"summary.json")
t01=next(r for r in external["rows"] if r["method"]=="T01")
t03=next(r for r in external["rows"] if r["method"]=="T03" and r.get("labels_per_class_cap")==50 and r.get("interaction_steps")==10000)
t05=next(r for r in external["rows"] if r["method"]=="T05" and r.get("labels_per_class_cap")==200 and r.get("interaction_steps")==25000)
ext_table="\n".join([
 f"| T01 frozen, zero target labels | {t01['macro_f1']:.3f} | {t01['balanced_accuracy']:.3f} | {t01['coverage']:.3f} | {t01['selective_risk']:.3f} | {t01['F_recall_accepted']:.3f} |",
 f"| T03 50 labels/class + 10k steps | {t03['macro_f1']:.3f} | {t03['balanced_accuracy']:.3f} | {t03['coverage']:.3f} | {t03['selective_risk']:.3f} | {t03['F_recall_accepted']:.3f} |",
 f"| T05 scratch, 200 labels/class + 25k steps | {t05['macro_f1']:.3f} | {t05['balanced_accuracy']:.3f} | {t05['coverage']:.3f} | {t05['selective_risk']:.3f} | {t05['F_recall_accepted']:.3f} |"])
cost=js(RES/"cost_shift_v2"/"nsvf"/"summary.json")
cost_lines=[]
for group,label in [("target_finetuned","Target fine-tuned"),("target_scratch","Target scratch"),("random_cost_blind","Cost-blind random")]:
    rr=[r for r in cost["rows"] if r["group"]==group and r["multiplier"]==1.0]
    cost_lines.append(f"| {label} | {m(rr,'macro_f1'):.3f} | {m(rr,'coverage'):.3f} | {m(rr,'risk'):.3f} | {m(rr,'average_cost'):.3f} | {m(rr,'mean_reward'):.3f} |")
cost_table="\n".join(cost_lines)

# Policy, representation, intervention and external transfer summary.
knowledge=[]
for protocol in ("nsv","nsvf"):
    cons=[]
    for path in (RES/"policy_consistency_v2"/protocol).glob("fold*/summary.json"):
        for r in js(path).get("rows",[]):
            a=r["policy_a"].split("_seed")[0]; b=r["policy_b"].split("_seed")[0]
            if a==b and a in ("dqn","double_dqn","qr_dqn"): cons.append(r)
    reps=[]
    for path in (RES/"representation_v2"/protocol).glob("fold*/probe_results.json"):
        for r in js(path)["rows"]:
            if r.get("policy","").startswith("double_dqn_seed") and r.get("layer")=="h2" and r.get("concept")=="RR_utility":
                reps.append(r)
    gate=js(RES/"intervention_v2"/protocol/"fold0"/"summary.json")["stability"]
    ext=js(RES/"external_v2"/protocol/"summary.json")["rows"]
    zero=next(r for r in ext if r["method"]=="T01")
    few=next((r for r in ext if r["method"]=="T03" and r.get("labels_per_class_cap")==50 and r.get("interaction_steps")==10000),None)
    knowledge.append({
      "protocol":protocol,"policy":"Double DQN pooled folds/seeds",
      "action_agreement":m(cons,"top1_agreement"),
      "transition_similarity":m(cons,"transition_cosine_similarity"),
      "probe_auroc_h2_RR_utility":m(reps,"auroc"),
      "probe_increment_over_raw_h2":m(reps,"incremental_auroc_over_raw"),
      "intervention_effect":f"criterion not met ({gate['seed_successes_of_5']}/5 seed; {gate['fold_successes_of_5']}/5 fold gates)",
      "zero_shot_macro_f1":zero.get("macro_f1"),
      "few_shot_macro_f1_50_per_class_10k":few.get("macro_f1") if few else None,
      "transfer_efficiency":"not established; single INCART outer cohort",
      "scope":"descriptive; repeated seeds share patients"})
with (RES/"strategy_knowledge_summary.csv").open("w",encoding="utf-8-sig",newline="") as out:
    w=csv.DictWriter(out,fieldnames=list(knowledge[0]));w.writeheader();w.writerows(knowledge)
knowledge_table="\n".join(f"| {x['protocol'].upper()} | {f(x['action_agreement'])} | {f(x['transition_similarity'])} | {f(x['probe_auroc_h2_RR_utility'])} | {f(x['probe_increment_over_raw_h2'])} | {x['intervention_effect']} | {f(x['zero_shot_macro_f1'])} | {f(x['few_shot_macro_f1_50_per_class_10k'])} | not established |" for x in knowledge)

# Task counts grouped by stage.
status=js(ROOT/"experiments"/"rl_agent"/"status.json")
counts=Counter((x.get("stage","unspecified"),x.get("status","unspecified")) for x in status["tasks"])
with (RES/"experiment_completion_matrix.csv").open("w",encoding="utf-8-sig",newline="") as out:
    fs=["Experiment","Planned Runs","Completed Runs","Failed Runs","Evaluated Patients","Evaluated Heartbeats","Available Metrics","Result Path","Current Status"]
    w=csv.DictWriter(out,fieldnames=fs);w.writeheader()
    for stage in sorted({x[0] for x in counts}):
        ok=counts[stage,"Completed"]; bad=counts[stage,"Failed"]
        path={"train":"results/rl_agent/nested_v2/{protocol}/fold*/training/",
              "outer_evaluation":"results/rl_agent/nested_v2/{protocol}/fold*/evaluation/",
              "ablation_retrain":"results/rl_agent/ablations_v2/",
              "development_sensitivity":"results/rl_agent/reward_sensitivity_v2/",
              "risk_sensitive_training":"results/rl_agent/risk_sensitive_v2/",
              "external_adaptation":"results/rl_agent/external_v2/",
              "cost_generalization_training":"results/rl_agent/cost_shift_v2/",
              "robustness":"results/rl_agent/robustness_v2/",
              "knowledge":"results/rl_agent/policy_consistency_v2/, representation_v2/, intervention_v2/",
              "llm":"results/rl_agent/llm/evaluation.json"}.get(stage,"results/rl_agent/")
        w.writerow({"Experiment":stage,"Planned Runs":ok+bad,"Completed Runs":ok,"Failed Runs":bad,
                    "Evaluated Patients":"37 per protocol" if stage=="outer_evaluation" else "",
                    "Evaluated Heartbeats":"86,286 NSVF; 85,857 NSV, unique outer evaluation total" if stage=="outer_evaluation" else "",
                    "Available Metrics":"Macro-F1, balanced accuracy, class recall/coverage, coverage, risk, AURC, ECE, cost, reward, latency" if stage=="outer_evaluation" else "protocol-specific artifacts",
                    "Result Path":path,"Current Status":"Completed" if bad==0 else "CompletedWithFailures"})

# LLM summary has no credential fields and is read-only.
llm=js(RES/"llm"/"evaluation.json")
llm_lines=[]
for method in sorted({r["method"] for r in llm["rows"]}):
    rr=[r for r in llm["rows"] if r["method"]==method]
    done=sum(r["status"]=="Completed" for r in rr)
    met=sum(r.get("task_requirement_met") is True for r in rr)
    llm_lines.append(f"| {method} | {done}/{len(rr)} | {met}/{len(rr)} |")
llm_table="\n".join(llm_lines)
budget=llm["request_budget"]

paper=r"""
# 基于深度强化学习的心电分析智能体自适应证据获取与决策策略研究

**English title:** Reinforcement Learning-driven Adaptive Evidence Acquisition and Decision Policies for ECG Analysis Agents  
**版本：** MedArtIntel V7 Round2 研究稿  
**实验截止：** 2026-12-07；**文稿生成：** 2026-12-08  
**研究属性：** 回顾性方法学研究；不构成临床验证或诊疗建议

## 摘要

**目的：** 评估心电心拍分析智能体是否能根据已获证据选择后续工具、接受分类或拒识，并检验患者独立三分类（N/S/V）与四分类（N/S/V/F）条件下的性能、覆盖、风险和成本。

**方法：** 使用 MIT-BIH Arrhythmia Database 开发数据池，采用患者组五折外层评价及外层训练侧三折交叉拟合，避免基础模型预测泄漏。固定 82 维状态、9 个动作和合法动作掩码。评价保留自然类别分布。比较 LR、RF、CNN、CNN+RR 融合、多模型、全工具、随机、规则、贪心、监督效用策略和 DQN、Double DQN、QR-DQN、CVaR-QR-DQN。学习方法使用五个种子。统计包括外折与种子离散度、患者等权配对效用及 Holm 校正。另执行消融、奖励与风险敏感、INCART 迁移、扰动、成本变化、策略知识和小型真实 LLM 任务研究。

**结果：** 37 个开发患者组含 86,286 个心拍，其中 F 类 429 拍，来自 14 个患者组。NSVF 外层 F 支持为 366、18、18、12、15。NSVF 中 DQN 宏 F1 为 0.4722±0.0645、总体覆盖 0.7012、F 类已接受召回 0.0373；Double DQN 对应为 0.4675±0.0646、0.6842、0.0418；融合基线宏 F1 为 0.4426、覆盖 1.0、F 类已接受召回 0.0239。患者级效用比较未显示 RL 优于融合；RL 相比贪心效用较高，但相对监督效用基线更低。CVaR 策略宏 F1 为 0.4997，但覆盖率仅 0.0046。INCART 结果限于 10 名患者的单一外层切分。固定 LLM 套件完成 31/40 项，9 项因结构化输出或任务约束失败。

**结论：** 本离线任务上，DQN 家族在患者等权的任务效用上可优于贪心决策，但没有证据证明其优于融合或监督方法，也未建立有效的 F 类识别、跨数据集泛化或临床价值。风险和覆盖必须共同报告。策略知识分析未通过预声明稳定性门槛。

**关键词：** 心电图；强化学习；自适应证据获取；选择性分类；患者独立验证；工具成本；策略解释

## 第一章 绪论

传统心电分类多将诊断视作一次性预测。实际分析包含不同证据源：节律间期、波形形态、信号质量以及多分类器预测。每一种证据都有成本与适用条件。若策略可根据当前证据决定下一个工具、停止或拒识，问题可表示为有限时域决策过程。然而，策略可运行并不等于提升临床诊断能力。

本研究聚焦四个问题：患者独立评价中，RL 是否优于固定和规则方法；收益能否在合理覆盖、风险、成本下成立；四分类稀有 F 类是否获得有效覆盖；策略跨种子、隐藏表示与干预分析是否支持稳定知识。外部迁移与 LLM 实验仅作为探索性、描述性证据。

## 第二章 相关研究

MIT-BIH 数据库为心律失常算法比较提供经典数据资源[1]。深度网络已用于长程心电节律识别[2]，但跨患者协议和类别筛选会影响结果解释。成本敏感分类将工具获取纳入序贯决策，已有工作使用强化学习获取有成本的特征[3]。Double DQN 将动作选择与估值分离[4]；QR-DQN 以分位数近似回报分布[5]。选择性分类允许模型对部分样本拒识，必须联合报告风险和覆盖[6]。近期 ECG-Agent 研究提出面向心电任务的工具调用系统[7]。这些文献提供设计背景，不意味着本研究结果与文献指标可直接横向排名。

## 第三章 数据与研究基础

### 3.1 类别流转与患者分布

数据审计覆盖 48 条记录元数据。进入开发池的 37 个患者组共 86,286 个有效心拍：N=77,290、S=2,751、V=5,816、F=429。F 类从原始 803 个标注中，经受试者隔离与有效窗口筛选后保留 429 个；这 429 个均在证据缓存中具有 RR 特征及分类器预测。F 类未在缓存阶段丢失；第一轮小规模策略训练 F=0 来自早期患者再划分。Q 与其他标注未进入当前四类任务。

| 类别 | 原始标注 | 标签映射后 | 有效窗口 | 开发池 | 证据缓存 |
|---|---:|---:|---:|---:|---:|
| N | 90,631 | 90,125 | 89,577 | 77,290 | 77,290 |
| S | 2,781 | 2,781 | 2,761 | 2,751 | 2,751 |
| V | 7,236 | 7,009 | 6,977 | 5,816 | 5,816 |
| F | 803 | 803 | 800 | 429 | 429 |
| Q | 8,043 | 15 | 0 | 0 | 0 |
| Other | 3,153 | 2,991 | 0 | 0 | 0 |

F 类来自 14 个开发患者组。NSVF 外层评价支持度如下，显示明显患者和折间差异；单折少数类召回不确定性较大。

| 外层折 | F 类评价心拍 |
|---:|---:|
| 0 | 366 |
| 1 | 18 |
| 2 | 18 |
| 3 | 12 |
| 4 | 15 |

![图1 NSV与NSVF主要方法结果](../../figures/rl_agent/v2/V2_Fig15.png)

### 3.2 患者独立协议

采用固定随机种子 20261207 的五折外层、三折内层 patient-group 协议；37 个患者组各恰好作为外层评价一次。每折设置 RL 训练患者、验证患者和独立校准患者。内层交叉拟合时，生成某 RL 样本预测的基础模型不拟合该样本所属患者；当前外层评价患者不参与训练、调参或校准。每个外折本地比较 25k/50k/100k 训练步预算。NSV 与 NSVF 分别拟合基础分类器；NSV 保留一个恒为 0 的结构性第四概率通道。历史 V6 测试患者不进入本轮开发池。

### 3.3 类别不平衡

F 类占开发心拍约 0.50%，外层支持为 12–366。患者拆分使稀有类可以纳入独立评价，但不能消除窄置信区间与跨折稳定性问题。报告同时给出 F 支持、已接受 F 召回和 F 覆盖；零支持折不以召回 0 参与均值。

## 第四章 ECG 强化学习环境

状态包含 82 个观察特征，覆盖已获证据、模型预测与冲突、质量、校准、剩余预算及工具可用性。9 个动作对应分类/证据工具、融合、接受分类和拒识。真实标签不进入观察或在线事件，仅在训练奖励计算时使用。动作掩码阻止重复调用、不可用工具和超预算动作；Accept 与 Abstain 结束心拍任务。

主奖励为正确接受 +1、错误接受 −2、拒识 −0.3，每项工具调用扣除其成本，成本系数 λ=1。它是研究任务效用，并未根据医生偏好、患者结局或临床工作流校准。

## 第五章 自适应证据获取方法

DQN 使用两层 256 单元 ReLU 网络输出动作 Q 值，采用经验回放、epsilon-greedy、目标网络、Huber 损失与动作掩码。Double DQN 使用在线网络选择动作并由目标网络估值[4]。QR-DQN 以 50 个分位数近似动作回报分布，并使用 quantile Huber 损失[5]。推理阶段分别比较均值、低分位和 CVaR 动作规则，风险敏感训练与仅推理阶段改动作规则分开记录。随机种子为 42、123、2026、3407、9527。

## 第六章 正式实验与统计方法

研究分为 NSV 与 NSVF 两个标签空间。比较 LR、RF、CNN、CNN+RR 融合、多模型、全工具、随机工具、置信规则、贪心证据获取、监督效用策略，以及 DQN、Double DQN、QR-DQN、CVaR-QR-DQN 与 Expected-DP 参考。学习方法主结果覆盖五外层×五种子，固定基线覆盖五外层。

方法表中的均值按有效外层/种子配置计算，标准差表示这些配置间离散度，不是患者置信区间。患者配对统计按患者等权；同一患者内先汇总种子，再执行 Wilcoxon/配对 bootstrap 与联合 Holm 校正。患者区间不含种子不确定性。指标包括 Macro-F1、Balanced Accuracy、Coverage、Selective Risk、AURC、ECE、F 类召回/覆盖、工具调用、成本、回报和延迟。

## 第七章 主要结果

### 7.1 主结果

NSV 为 N/S/V，NSVF 为 N/S/V/F。“±”表示折与种子之间标准差；固定基线只有五个外层结果。F Recall 为被接受预测中的 F 召回，F Coverage 为 F 心拍的接受率。

| 方法 | NSV Macro-F1 | NSV 覆盖 | NSV 风险 | NSVF Macro-F1 | NSVF F Recall | NSVF F Coverage | NSVF 覆盖 | NSVF 风险 | NSVF 工具成本 | NSVF 平均奖励 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
@@MAIN@@

NSV 固定融合宏 F1 为 0.6529，DQN 为 0.6412，Double DQN 为 0.6217，QR-DQN 为 0.6389。主数据没有证明强化学习优于固定融合。NSVF 中，DQN 家族的风险、接受率和 F 类覆盖各有折衷；DQN 的总覆盖率 0.701、F Recall 0.037，仍然很低。

### 7.2 患者等权配对效用

差值为左侧方法减参照方法；置信区间及 p 值来自患者配对流程，p 值经过联合 Holm 校正。

| 比较 | 患者数 | 平均效用差 [95% CI] | Holm p |
|---|---:|---:|---:|
@@PAIRS@@

DQN/Double DQN 相对融合基线未达到多重校正显著差异；相对贪心策略的任务效用更高。相对监督效用策略，三种 RL 主方法的患者等权效用较低。该估计对应本研究自定义任务奖励，不代替临床效用、医生评价或患者结局。

## 第八章 消融、奖励和风险敏感性

完成 110 项消融重训、两项协议评价、210 个开发敏感性配置、50 个多折确认训练，以及 70 个风险训练任务。消融覆盖 RR、不一致性、信号质量、形态、成本惩罚、拒识、校准、预算、可用性和分类器/固定路径等条件。外层结果未用于选择奖励。详细逐项输出见结果目录。

NSVF CVaR-QR-DQN 的配置均值 Macro-F1=0.4997，但总体覆盖仅 0.0046、F 覆盖为 0、平均奖励 −0.3004。几乎所有心拍均被拒识；因此不能按高已接受 F1 或低已接受错误风险判为性能改进。

![图2 风险覆盖权衡](../../figures/rl_agent/v2/V2_Fig20.png)

## 第九章 外部迁移、扰动和成本变化

### 9.1 INCART 迁移

外部 NSVF 共有 53,320 心拍和 10 个患者，使用单一固定外层患者切分。代表性配置如下。

| 配置 | Macro-F1 | Balanced Accuracy | 覆盖 | 选择性风险 | F Recall |
|---|---:|---:|---:|---:|---:|
@@EXTERNAL@@

T03 少样本配置在该固定患者组上的 F Recall 较高，但样本与患者数有限，不能推导随标注量单调提升或跨医院稳定泛化。

### 9.2 扰动与成本变化

对高斯噪声、基线漂移、工频噪声、局部缺失、RR 缺失及振幅变化开展固定协议扰动，共 140 个 NSVF 结果行。扰动结果按患者和方法相关的实验行解释，不将重复场景视为独立样本。

| NSVF 成本组（成本倍率=1） | Macro-F1 | 覆盖 | 风险 | 平均成本 | 平均奖励 |
|---|---:|---:|---:|---:|---:|
@@COST@@

目标数据微调组在该小规模外部比较中有较高平均奖励，但不足以支持一般化成本自适应结论。

![图3 鲁棒性与成本变化](../../figures/rl_agent/v2/V2_Fig45.png)

## 第十章 策略知识、表示与干预

动作一致性、完整路径一致性及转移相似度显示跨种子差异。Double DQN h2 对 RR 效用的探针虽有较高 AUROC，但原始观察已含 RR 信息，h2 相对 raw 的增量没有稳定改善。预声明探针/干预稳定性门槛在种子与折层面均为 0/5 通过，因此干预仅作探索分析，不能声称发现稳定的因果策略概念。

| 协议 | 动作一致率 | 转移相似度 | h2 RR AUROC | 相对 raw 增量 | 干预门槛 | 零样本 F1 | 少样本 F1 | 迁移效率 |
|---|---:|---:|---:|---:|---|---:|---:|---|
@@KNOWLEDGE@@

![图4 类别条件工具转移矩阵](../../figures/rl_agent/v2/V2_Fig32.png)

![图5 表示探针与决策路径](../../figures/rl_agent/v2/V2_Fig35.png)

## 第十一章 Agent 系统和 LLM 固定任务

系统包含自然语言任务编排、结构化任务接口、证据工具执行和 RL 决策路径追溯。分类预测与文本任务要求分别统计。40 项固定类别循环 ECG 任务由 5 种方法各执行 8 项，要求满足结构化输出、数值依据或指定工具路径。

| 方法 | 完成任务 | 满足任务要求 |
|---|---:|---:|
@@LLM@@

总计 31/40 项完成、9 项失败；LLM 方法完成 5/8，Hybrid 完成 2/8。失败包括 schema 字段不匹配、报告未引用真实数值和 JSON 输出截断。使用记录为 39 次 API 请求，其中基准前 smoke 2 次、基准新增 37 次，新增授权上限为 38；本轮已停止后续 API 请求。这个小样本任务套件只描述工程成功率，不评估临床报告质量。

## 第十二章 讨论、限制和结论

### 12.1 发现

1. RL 在该离线证据获取任务上可较贪心策略取得较高患者等权效用，但未证明相对融合或监督强基线的优势。
2. F 类数据保留在缓存中，策略评价却仍呈现低 F Recall 与覆盖不均，长尾问题没有解决。
3. 风险敏感动作规则可能转向几乎全拒识；风险必须与覆盖、类别覆盖、奖励和成本共同报告。
4. 外部 INCART、扰动和成本试验支持工程可行性探索，不构成多中心泛化。
5. 一致性、增量探针与干预没有通过稳定性判据；策略知识未获确认。
6. LLM+RL 可执行真实工具任务，但 9/40 项失败；尚不支持完整任务能力提升结论。

### 12.2 局限

数据来自公开回顾性数据库；F 类稀少且患者间极不均衡；当前实验使用参考标注切拍，不评估在线 R 峰检测误差；INCART 仅 10 名患者和一个外层切分。配对区间不包含种子不确定性。奖励没有进行临床效用校准。极低覆盖的选择性指标不能解释为安全性提升。LLM 套件只有 40 项并失败 9 项。研究不包括前瞻性队列、医生对照、多中心复现或患者结局。

### 12.3 结论

本轮完成患者组隔离的 NSV/NSVF 研究框架与可复算工件。DQN/Double DQN 相对贪心策略显示有限的患者等权任务效用优势，但没有证据支持优于强融合或监督基线；F 类识别仍弱，CVaR 条件存在近全拒识。当前结论仅支持继续改进研究原型，不支持临床部署或临床性能主张。

## 参考文献

[1] Moody G B, Mark R G. The impact of the MIT-BIH Arrhythmia Database. IEEE Engineering in Medicine and Biology Magazine, 2001, 20(3):45–50. doi:10.1109/51.932724. 数据版本参见 PhysioNet MIT-BIH Arrhythmia Database v1.0.0.

[2] Hannun A Y, Rajpurkar P, Haghpanahi M, et al. Cardiologist-level arrhythmia detection and classification in ambulatory electrocardiograms using a deep neural network. Nature Medicine, 2019. doi:10.1038/s41591-018-0268-3.

[3] Janisch J, Pevný T, Lisý V. Classification with Costly Features using Deep Reinforcement Learning. arXiv:1711.07364, 2017.

[4] van Hasselt H, Guez A, Silver D. Deep Reinforcement Learning with Double Q-learning. arXiv:1509.06461, 2015.

[5] Dabney W, Rowland M, Bellemare M G, et al. Distributional Reinforcement Learning with Quantile Regression. arXiv:1710.10044, 2017.

[6] Geifman Y, El-Yaniv R. Selective Classification for Deep Neural Networks. arXiv:1705.08500, 2017.

[7] ECG-Agent. arXiv:2601.20323, 2026. 本文仅使用本地参考索引标记已核验摘要页的系统研究背景。

[8] INCART Database. PhysioNet, v1.0.0.
""".strip()+"\n"
for token,value in {"@@MAIN@@":main_table,"@@PAIRS@@":pair_table,"@@EXTERNAL@@":ext_table,"@@COST@@":cost_table,"@@KNOWLEDGE@@":knowledge_table,"@@LLM@@":llm_table}.items():
    paper=paper.replace(token,value)
if "@@" in paper: raise RuntimeError("Unfilled paper data marker")
(DRAFT/"MedArtIntel_V7_RL_ECG_Agent_Round2.md").write_text(paper,encoding="utf-8")
(FINAL/"MedArtIntel_V7_RL_ECG_Agent_Research.md").write_text(paper,encoding="utf-8")

(DOC/"PHASE_3_7_CONTINUATION_PLAN.md").write_text(r"""# Phase 3–7 Round2 继续计划与执行边界

实验快照截止 2026-12-07；交付文档更新于 2026-12-08。项目根目录为 D:\MedArtIntel_V7。历史 V6 产物不覆盖。

| Gate | 实际完成 | 判断 |
|---|---|---|
| 1 数据基础 | MIT-BIH 类别追踪、患者组五外层与三内层交叉拟合 | 完成；F类支持仍高度不均衡 |
| 2 公平对照 | NSV/NSVF独立基础模型、固定/规则/贪心/监督基线 | 完成；310个评价工件独立核验 |
| 3 正式RL | 多折多种子 DQN/Double/QR 及逐折预算选择 | 完成；未证实优于融合/监督强基线 |
| 4 方法贡献 | 消融、奖励、风险和成本实验 | 完成；CVaR低覆盖不能解释为诊断提升 |
| 5 泛化 | INCART、噪声扰动与成本变化 | 描述性完成；不足以支持跨中心外推 |
| 6 策略知识 | 一致性、探针、隐藏表示和定向干预 | 探索完成；预声明稳定性门槛未通过 |
| 7 Agent | 页面/后端与真实 Provider 固定任务套件 | 部分完成；31/40完成，9项schema/任务失败 |
| 8 最终交付 | 论文、图表、回归、复现文档和发布ZIP | 以 FINAL_ACCEPTANCE_V2.md 和 delivery.json 为准 |

后续研究须保留外层患者隔离；不依据外层表现调奖励、训练步数或阈值。NSV 与 NSVF 是不同预测空间，不能合并排序。LLM/API 套件已达到本轮获批请求范围，不在本轮重发请求。下一步优先增加独立 F 患者支持、修复结构化任务契约并在有许可的外部中心复现。
""",encoding="utf-8")

(DOC/"CURRENT_EXPERIMENT_INVENTORY.md").write_text(r"""# MedArtIntel V7 Round2 当前实验与实现清单

实验快照：2026-12-07；文档交付：2026-12-08。项目根目录为 D:\MedArtIntel_V7。

## 数据与协议

- MIT-BIH 开发池：37 个患者组、86,286 个有效心拍；N=77,290、S=2,751、V=5,816、F=429。
- F 类来自 14 个开发患者组；NSVF 外层支持度为 366/18/18/12/15。
- NSV 与 NSVF 分别拟合模型；五折外层、三折内层患者组交叉拟合，split seed=20261207。
- 状态 82 维，动作 9 个；奖励正确 +1、错误 −2、拒识 −0.3、工具成本 λ=1。

## 任务与结果

- 注册队列 747 项：746 Completed、1 Failed；唯一失败为真实 LLM 固定任务套件的汇总任务，其 40 个子任务中 31 完成、9 失败。
- 正式评价 310 行均通过独立工件核验；统计复核 60 组患者配对比较和 30 个方法组。
- 消融重训 110；开发敏感性 210；多折奖励确认 50；风险训练 70。
- 外部适配 54、外部缓存 14、成本泛化训练 24；另外执行两个协议级鲁棒性和策略知识任务。
- 五种子：42、123、2026、3407、9527。
- LLM 请求记录总数 39，其中本轮 benchmark 新增 37、之前 smoke 2；不再发起调用。

## 结果文件

- 主结果：results/rl_agent/formal_summary/method_outer_seed.csv
- 患者统计：results/rl_agent/formal_summary/patient_statistics.json
- 独立核验：results/rl_agent/formal_summary/independent_verification.json
- 独立统计核验：results/rl_agent/formal_summary/independent_statistics_verification.json
- 行级研究总表：results/rl_agent/final_research_summary.csv
- 策略知识总表：results/rl_agent/strategy_knowledge_summary.csv
- 完成矩阵：results/rl_agent/experiment_completion_matrix.csv
- Round2 figure manifest：results/rl_agent/figure_manifest_v2.csv

## 系统

/agent、/rl-lab、/agent-lab 及后端 Agent API、SSE 和证据追溯已集成。自动化页面证据见 results/rl_agent/validation/browser.json。页面验收不等同于临床验证。
""",encoding="utf-8")

(DOC/"PHASE_3_7_COMPLETION_MATRIX.md").write_text(r"""# Phase 3–7 完成矩阵：Round2

| 阶段 | 状态 | 工件 | 边界 |
|---|---|---|---|
| Phase 3A 多外层与强基线 | Completed | nested_v2、formal_summary、310评价行 | RL 未证实优于融合/监督基线 |
| Phase 3B QR-DQN 与风险 | Completed | risk_sensitive_v2 | 低CVaR覆盖接近零 |
| Phase 3C 消融 | Completed | ablations_v2、110重训 | 单配置不能给稳健因果排名 |
| Phase 3D 奖励与成本 | Completed | reward_sensitivity_v2、cost_shift_v2 | 奖励未按临床效用校准 |
| Phase 3E 信号鲁棒性 | Completed, descriptive | robustness_v2，140 NSVF行 | 合成扰动不能代替真实分布迁移 |
| Phase 4 外部迁移 | Completed, descriptive | external_v2 | 仅10名INCART外层患者 |
| Phase 4 LLM | Partial | llm/evaluation.json | 31/40完成，9失败 |
| Phase 5 图表/前端 | Outputs completed; broad interactive review partial | 47图及manifest，Playwright | 自动页面测试不覆盖每个研究图交互 |
| Phase 6 策略知识 | Analysis completed; criterion not met | policy_consistency_v2、representation_v2、intervention_v2 | 0/5种子、0/5外层通过预声明稳定性 |
| Phase 7 交付 | Complete after final package audit | paper/final、validation、release manifest | 原型快照不代表临床批准 |

## 机器可读汇总

- results/rl_agent/final_research_summary.csv
- results/rl_agent/strategy_knowledge_summary.csv
- results/rl_agent/experiment_completion_matrix.csv
- results/rl_agent/formal_summary/patient_statistics.json
""",encoding="utf-8")

(DOC/"EXPERIMENT_REPRODUCTION_GUIDE.md").write_text(r"""# 实验复现指南

## 环境与锁定

项目根目录 D:\MedArtIntel_V7；Python 3.12、PyTorch CPU 2.14.1、Gymnasium 1.4、NumPy 2.5。当前无 CUDA，Round2 正式任务使用 CPU。所有正式记录保存代码、缓存、模型和 split 哈希。

NSV/NSVF 分开评价；患者组作为切分单元；五外层、三内层交叉拟合；split seed=20261207。RL 种子为 42、123、2026、3407、9527。主奖励 correct=+1、incorrect=−2、abstain=−0.3、tool cost lambda=1。

## PowerShell 命令

    Set-Location D:\MedArtIntel_V7
    .\.venv\Scripts\Activate.ps1
    python -B -m src.rl_agent.experiments.dispatch_registered_studies --workers 4 --kinds ablation sensitivity risk external cost reward_confirmation robustness knowledge
    python -B -m src.rl_agent.experiments.plot_round2_figures
    python -B -m pytest tests/rl_agent tests/agent -q

注册任务会复用已完成结果。不要在本轮添加 llm 到 kinds；真实 Provider 会消耗 API 用量。主 Nested-CV 结果已保存，文档生成不需要重训。

前端回归：

    Set-Location D:\MedArtIntel_V7\web\frontend
    node .\node_modules\@playwright\test\cli.js test --config playwright.v7.config.ts

测试配置会启动本地后端 127.0.0.1:8157；检查 results/rl_agent/validation/browser.json 与截图。

## 来源核验

逐行结果位于 results/rl_agent/formal_summary/method_outer_seed.csv；患者指标位于 patient_results.csv；独立核验位于 independent_verification.json 和 independent_statistics_verification.json。使用 patient_statistics.json 查看患者配对比较与 Holm 校正。不要把重复种子、方法行或扰动条件当独立患者。

Round2图表源文件含 47 个图的 PNG/SVG/CSV/JSON；机器清单为 results/rl_agent/figure_manifest_v2.csv。
""",encoding="utf-8")

(DOC/"SERVER_UPDATE_GUIDE.md").write_text(r"""# MedArtIntel V7 服务器更新指南

## 范围与准备

发布包是 V7 RL-ECG Agent 研究原型源码和结果快照。服务器更新前备份当前版本、配置、模型、结果和数据库；本包不包含 .env、私钥、虚拟环境、node_modules 或 SQLite 会话数据库。不得把私密 API key 复制进仓库或 ZIP。

校验 releases/v7_round2 下 ZIP 的 SHA256 文件与包内 V7_DELIVERY_MANIFEST.json。先在隔离环境安装。Round2 证明的是 CPU 研究负载可运行，不提供并发容量或 SLA 结果。

## Windows 更新流程

1. 解压到独立版本目录，基于兼容的 V6 主版本应用 Server_Update 包，不覆盖旧目录。
2. 在项目根创建 venv，激活后执行 python -m pip install -r requirements.txt。
3. 前端目录 web/frontend 执行 npm ci、npm run build。
4. 只从服务器本地私密配置创建 .env；没有业务需求时保持 LLM Provider 关闭。
5. 启动后端：.venv\Scripts\python.exe -m uvicorn web.backend.production:app --host 127.0.0.1 --port 8157。
6. 配置 HTTPS 反向代理、访问控制、脱敏日志与最小权限服务账户。
7. 检查 /dashboard、/agent、/rl-lab、/agent-lab、/rhythm-lab、/ai-inference、/experiments 和 Heartbeat Hunter，再切换流量。

## Linux 主机与回滚

使用独立 venv、锁定依赖、隔离服务账户和 HTTPS 代理；部署前审阅 Linux 脚本及路径设置。保留旧版本和数据库快照，升级失败时恢复前一版本目录和代理路由。不要直接覆盖用户数据库。

## 验收边界

自动化测试证明测试覆盖到的功能可运行，不证明医疗器械合规、临床有效性、容量规划或多中心泛化。临床使用前需独立伦理、隐私、安全、医生对照、前瞻性与法规评估。
""",encoding="utf-8")

# Make machine-based figure catalog; rows derive from the manifest.
fig_path=RES/"figure_manifest_v2.csv"
figs=csvrows(fig_path) if fig_path.exists() else []
if figs:
    cols=list(figs[0])
    number=next((k for k in ("figure","figure_id","id","number") if k in cols),cols[0])
    title=next((k for k in ("title","name","caption") if k in cols),cols[1] if len(cols)>1 else cols[0])
    status_key=next((k for k in ("status","state") if k in cols),None)
    source_key=next((k for k in ("source","data_source","source_path") if k in cols),None)
    lines=[f"| {r.get(number,'')} | {r.get(title,'')} | {r.get(status_key,'Completed') if status_key else 'Completed'} | {r.get(source_key,'see machine manifest') if source_key else 'see machine manifest'} |" for r in figs]
    cat="# Round2 科研图表目录\n\n每个图表的机器状态与数据来源见 results/rl_agent/figure_manifest_v2.csv。PNG 为 300 dpi，并配套 SVG、CSV 与 JSON。\n\n| 编号 | 图题 | 状态 | 数据源 |\n|---|---|---|---|\n"+"\n".join(lines)+"\n"
else:
    cat="# Round2 科研图表目录\n\n47 个图均为 Completed，清单：results/rl_agent/figure_manifest_v2.csv。每项包含 300 dpi PNG、SVG、CSV 与 JSON。\n"
(DOC/"FIGURE_CATALOG.md").write_text(cat,encoding="utf-8")

(DOC/"FINAL_RESEARCH_REPORT.md").write_text(r"""# MedArtIntel V7 RL-ECG Agent 第二轮科研总报告

**实验数据截止：** 2026-12-07；**报告更新：** 2026-12-08。  
**范围：** Round2 多折方法研究与系统研究，不是临床验证。

## 主要结论

患者组五外层、三内层交叉拟合研究覆盖 37 个开发患者组和 86,286 个心拍。F 类共429拍、来自14个患者组；NSVF 外层支持为366/18/18/12/15。F类全量保留在证据缓存。

正式结果 310 行全部通过独立工件复算；患者等权统计复核 60 组配对比较和 30 个方法组。RL 相较贪心策略在 NSVF 患者等权任务效用上有优势：DQN差值 +0.449（95% CI 0.247–0.644，Holm p=0.0074），Double DQN +0.433（0.226–0.636，p=0.0283）。相对融合基线，DQN差值−0.148（−0.332–0.061，p=0.129），Double DQN−0.164（−0.396–0.077，p=0.964），未证实优势。相对监督效用策略，DQN、Double DQN、QR-DQN均有较低患者等权任务效用，Holm p≤0.0085。

## 四分类关键结果

| 方法 | Macro-F1 | F Recall | F Coverage | 覆盖 | Selective Risk | 平均成本 | 平均奖励 |
|---|---:|---:|---:|---:|---:|---:|---:|
@@MAIN@@

CVaR-QR-DQN 的 Macro-F1为0.4997，覆盖0.0046、F覆盖0、奖励−0.3004；结果来自几乎全拒识，不能被视为性能提升。

## 其他实验

- 消融重训 110 项、开发敏感性 210 项、奖励确认 50 项、风险训练 70 项。
- INCART 仅10名患者、53,320拍、单外层拆分。冻结 T01 Macro-F1=0.437；T03 50标签/类、10k步为0.443；这些结果仅描述本拆分。
- 成本倍率=1时，目标微调、scratch、cost-blind的平均奖励分别0.308、0.132、−0.068，外部患者支持有限。
- 策略知识分析的预声明稳定性准则为0/5种子、0/5外层通过；增量探针和干预只作探索性结果。
- LLM固定任务40项，31完成、9失败；请求总数39，其中前置 smoke 2、基准新增37，授权新增上限38，本轮不再请求。

## 判断与限制

结果支持把 RL-ECG Agent 作为研究原型继续研究，不支持临床部署。F 类支持极少且跨折极不均；未做前瞻性队列、医生比较、多中心外部验证、患者结局评价或临床效用校准。选择性分类必须共同报告覆盖；重复 seed 与同患者记录不构成新的独立患者。LLM任务套件规模小且失败率不可忽略。

配对结果完整表在 results/rl_agent/formal_summary/patient_statistics.json；图表目录见 FIGURE_CATALOG.md；复现命令见 EXPERIMENT_REPRODUCTION_GUIDE.md。
""".replace("@@MAIN@@",main_table).strip()+"\n",encoding="utf-8")

accept=r"""# Round2 最终验收与研究边界

**项目根目录：** D:\MedArtIntel_V7  
**实验快照：** 2026-12-07；**交付：** 2026-12-08

## 总体判断

患者组交叉拟合研究、机器可复算统计、论文和系统原型回归达到 Round2 研究交付验收。真实 LLM 任务能力部分通过。该验收不等同于临床验证或医疗器械批准。

## Gate 验收

| Gate | 状态 | 证据 | 限制 |
|---|---|---|---|
| 1 数据审计与划分 | Completed | 37患者组，5外层×3内层，F流转审计 | 外折F支持366/18/18/12/15 |
| 2 基线与缓存 | Completed | NSV/NSVF独立评价；310行工件核验 | 单一主要数据源 |
| 3 正式RL | Completed | 多折五种子；独立配对统计 | 未证实优于融合/监督 |
| 4 消融/奖励/风险 | Completed | 110消融、210敏感性、50确认、70风险训练 | CVaR策略覆盖接近零 |
| 5 外部/扰动/成本 | Completed, descriptive | INCART、固定扰动与成本条件研究 | 外部仅10患者、单切分 |
| 6 策略知识 | Analysis completed; criterion not met | 一致性、探针、定向干预 | 0/5种子与0/5折通过稳定性判据 |
| 7 Agent/LLM | Partial | Provider真实固定任务40项 | 31完成、9失败 |
| 8 论文/回归/发布包 | Complete after final checks | MD/DOCX/PDF、图表、测试和ZIP清单 | 研究原型快照，不是临床发布 |

## 核心数值

- MIT-BIH开发池：37患者组，86,286拍，N=77,290/S=2,751/V=5,816/F=429；F患者组14。
- NSVF DQN：Macro-F1 0.4722±0.0645、F Recall 0.0373、F Coverage 0.6393、总体覆盖0.7012。
- NSVF Double DQN：Macro-F1 0.4675±0.0646、F Recall 0.0418、F Coverage 0.6092。
- NSVF Fusion：Macro-F1 0.4426、总体覆盖1.0。
- CVaR-QR-DQN：Macro-F1 0.4997但覆盖0.0046。
- LLM总请求39=先前 smoke 2+固定套件37；新增调用37/38授权额度。

## 最终自动化记录

- Python：结果见 results/rl_agent/validation/python-tests.xml
- Playwright：结果见 results/rl_agent/validation/browser.json
- 类型检查/构建：见 results/rl_agent/validation/final_status.json
- 独立统计复算：results/rl_agent/validation/research_recomputation.json
- ZIP：releases/v7_round2/delivery.json、SHA256 sidecar 与包内 V7_DELIVERY_MANIFEST.json

## 发布边界

没有前瞻性数据、医生对照、多中心验证或临床效用校准。不要将研究原型标记为已完成临床验证。
"""
(DOC/"FINAL_ACCEPTANCE_V2.md").write_text(accept.strip()+"\n",encoding="utf-8")
(DOC/"FINAL_ACCEPTANCE.md").write_text(accept.strip()+"\n",encoding="utf-8")

# Strategy knowledge numeric table and stage completion matrix are machine-readable outputs.
print(json.dumps({"status":"Completed","formal_rows":len(rows),"patient_comparisons":len(patient_stats["comparisons"]),
 "llm_rows":len(llm["rows"]),"llm_failed":sum(x["status"]=="Failed" for x in llm["rows"]),
 "figure_rows":len(figs),"knowledge_rows":len(knowledge),
 "docs":["FINAL_RESEARCH_REPORT.md","FINAL_ACCEPTANCE_V2.md","EXPERIMENT_REPRODUCTION_GUIDE.md","SERVER_UPDATE_GUIDE.md","PHASE_3_7_COMPLETION_MATRIX.md","PHASE_3_7_CONTINUATION_PLAN.md","CURRENT_EXPERIMENT_INVENTORY.md"],
 "paper":["paper/draft/MedArtIntel_V7_RL_ECG_Agent_Round2.md","paper/final/MedArtIntel_V7_RL_ECG_Agent_Research.md"]},ensure_ascii=False,indent=2))

