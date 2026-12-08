# 基于深度强化学习的心电分析智能体自适应证据获取与决策策略研究

**English title:** Reinforcement Learning-driven Adaptive Evidence Acquisition and Decision Policies for ECG Analysis Agents

**版本：** MedArtIntel V7 Round2 研究稿（含 Agent V3.1 联调更新）

**RL 实验截止：** 2026-12-07；**API 实验与文稿更新：** 2026-12-08

**研究属性：** 回顾性方法学研究；不构成临床验证或诊疗建议

## 摘要

**目的：** 评估心电心拍分析智能体是否能根据已获证据选择后续工具、接受分类或拒识，并检验患者独立三分类（N/S/V）与四分类（N/S/V/F）条件下的性能、覆盖、风险和成本。

**方法：** 使用 MIT-BIH Arrhythmia Database 开发数据池，采用患者组五折外层评价及外层训练侧三折交叉拟合，避免基础模型预测泄漏。固定 82 维状态、9 个动作和合法动作掩码。评价保留自然类别分布。比较 LR、RF、CNN、CNN+RR 融合、多模型、全工具、随机、规则、贪心、监督效用策略和 DQN、Double DQN、QR-DQN、CVaR-QR-DQN。学习方法使用五个种子。统计包括外折与种子离散度、患者等权配对效用及 Holm 校正。另执行消融、奖励与风险敏感、INCART 迁移、扰动、成本变化、策略知识和小型真实 LLM 任务研究。

**结果：** 37 个开发患者组含 86,286 个心拍，其中 F 类 429 拍，来自 14 个患者组。NSVF 外层 F 支持为 366、18、18、12、15。NSVF 中 DQN 宏 F1 为 0.4722±0.0645、总体覆盖 0.7012、F 类已接受召回 0.0373；Double DQN 对应为 0.4675±0.0646、0.6842、0.0418；融合基线宏 F1 为 0.4426、覆盖 1.0、F 类已接受召回 0.0239。患者级效用比较未显示 RL 优于融合；RL 相比贪心效用较高，但相对监督效用基线更低。CVaR 策略宏 F1 为 0.4997，但覆盖率仅 0.0046。INCART 结果限于 10 名患者的单一外层切分。初版固定任务套件完成 31/40 项工作流、22/40 项满足任务要求。随后 GPT / DS 的 48 项完整 ECG 任务中 47 项满足要求，动作契约修复后的独立定向复测为 9/9；这些结果反映工程任务执行情况，不代表分类准确率。

**结论：** 本离线任务上，DQN 家族在患者等权的任务效用上可优于贪心决策，但没有证据证明其优于融合或监督方法，也未建立有效的 F 类识别、跨数据集泛化或临床价值。风险和覆盖必须共同报告。策略知识分析未通过预声明稳定性门槛。

**关键词：** 心电图；强化学习；自适应证据获取；选择性分类；患者独立验证；工具成本；策略解释

## Abstract

Objective: To evaluate whether an ECG heartbeat analysis agent can select subsequent evidence tools, accept a classification or abstain, and to examine performance, coverage, risk and acquisition cost under patient-independent three-class (N/S/V) and four-class (N/S/V/F) evaluation.

Methods: The development pool of the MIT-BIH Arrhythmia Database was evaluated using five outer patient-group folds and three-fold cross-fitting within outer training data. The environment used 82 observed features, nine actions and legal-action masks, retaining the natural class distribution. Fixed classifiers, fusion, rule-based, greedy and supervised utility policies were compared with DQN, Double DQN, QR-DQN and CVaR-QR-DQN. Learned policies used five seeds. Patient-paired utility statistics and Holm correction complemented fold/seed variability. Additional studies examined ablation, sensitivity, INCART transfer, perturbations, costs, policy representations and fixed LLM tasks.

Results: The development pool contained 86,286 beats from 37 patient groups, including 429 F beats from 14 groups. Outer-fold F supports were 366, 18, 18, 12 and 15. In NSVF, DQN achieved macro-F1 0.4722±0.0645, coverage 0.7012 and accepted F recall 0.0373; Double DQN achieved 0.4675±0.0646, 0.6842 and 0.0418. Fusion achieved macro-F1 0.4426, full coverage and accepted F recall 0.0239. Patient-level utility did not establish superiority over fusion; RL exceeded greedy utility but underperformed the supervised utility baseline. CVaR macro-F1 was 0.4997 with coverage only 0.0046. INCART results involved ten patients and one outer split. The original fixed suite completed 31/40 workflows and met requirements in 22/40 tasks. The later GPT/DS ECG benchmark met requirements in 47/48 tasks, with a separate targeted post-fix regression of 9/9.

Conclusion: DQN-family policies showed limited patient-weighted utility gains over greedy decisions in this offline setting, without established superiority over strong fusion or supervised baselines. F recognition, external generalization and stable policy concepts remain unestablished. Coverage must accompany selective risk, and engineering task success does not establish classification accuracy or clinical value.

**Key words:** electrocardiogram; reinforcement learning; adaptive evidence acquisition; selective classification; patient-independent evaluation; tool cost

<!--TOC-->

## 第1章 绪论

传统心电分类多将诊断视作一次性预测。实际分析包含不同证据源：节律间期、波形形态、信号质量以及多分类器预测。每一种证据都有成本与适用条件。若策略可根据当前证据决定下一个工具、停止或拒识，问题可表示为有限时域决策过程。然而，策略可运行并不等于提升临床诊断能力。

本研究聚焦四个问题：患者独立评价中，RL 是否优于固定和规则方法；收益能否在合理覆盖、风险、成本下成立；四分类稀有 F 类是否获得有效覆盖；策略跨种子、隐藏表示与干预分析是否支持稳定知识。外部迁移与 LLM 实验仅作为探索性、描述性证据。

## 第2章 相关研究

MIT-BIH 数据库为心律失常算法比较提供经典数据资源[1]。深度网络已用于长程心电节律识别[2]，但跨患者协议和类别筛选会影响结果解释。成本敏感分类将工具获取纳入序贯决策，已有工作使用强化学习获取有成本的特征[3]。Double DQN 将动作选择与估值分离[4]；QR-DQN 以分位数近似回报分布[5]。选择性分类允许模型对部分样本拒识，必须联合报告风险和覆盖[6]。近期 ECG-Agent 研究提出面向心电任务的工具调用系统[7]。这些文献提供设计背景，不意味着本研究结果与文献指标可直接横向排名。

## 第3章 数据与研究基础

### 3.1 类别流转与患者分布

数据审计覆盖 48 条记录元数据。进入开发池的 37 个患者组共 86,286 个有效心拍：N=77,290、S=2,751、V=5,816、F=429。F 类从原始 803 个标注中，经受试者隔离与有效窗口筛选后保留 429 个；这 429 个均在证据缓存中具有 RR 特征及分类器预测。F 类未在缓存阶段丢失；第一轮小规模策略训练 F=0 来自早期患者再划分。Q 与其他标注未进入当前四类任务。

表3-1 N/S/V/F 类别流转

| 类别 | 原始标注 | 标签映射后 | 有效窗口 | 开发池 | 证据缓存 |
|---|---|---|---|---|---|
| N | 90,631 | 90,125 | 89,577 | 77,290 | 77,290 |
| S | 2,781 | 2,781 | 2,761 | 2,751 | 2,751 |
| V | 7,236 | 7,009 | 6,977 | 5,816 | 5,816 |
| F | 803 | 803 | 800 | 429 | 429 |
| Q | 8,043 | 15 | 0 | 0 | 0 |
| Other | 3,153 | 2,991 | 0 | 0 | 0 |


F 类来自 14 个开发患者组。NSVF 外层评价支持度如下，显示明显患者和折间差异；单折少数类召回不确定性较大。

表3-2 NSVF 外层 F 类支持

| 外层折 | F 类评价心拍 |
|---|---|
| 0 | 366 |
| 1 | 18 |
| 2 | 18 |
| 3 | 12 |
| 4 | 15 |


![图3-1 NSV与NSVF主要方法结果](../../figures/rl_agent/v2/V2_Fig15.png)

### 3.2 患者独立协议

采用固定随机种子 20261207 的五折外层、三折内层 patient-group 协议；37 个患者组各恰好作为外层评价一次。每折设置 RL 训练患者、验证患者和独立校准患者。内层交叉拟合时，生成某 RL 样本预测的基础模型不拟合该样本所属患者；当前外层评价患者不参与训练、调参或校准。每个外折本地比较 25k/50k/100k 训练步预算。NSV 与 NSVF 分别拟合基础分类器；NSV 保留一个恒为 0 的结构性第四概率通道。历史 V6 测试患者不进入本轮开发池。

### 3.3 类别不平衡

F 类占开发心拍约 0.50%，外层支持为 12–366。患者拆分使稀有类可以纳入独立评价，但不能保证置信区间足够窄或结果跨折稳定。报告同时给出 F 支持、已接受 F 召回和 F 覆盖；零支持折不以召回 0 参与均值。

## 第4章 ECG 强化学习环境

状态包含 82 个观察特征，覆盖已获证据、模型预测与冲突、质量、校准、剩余预算及工具可用性。9 个动作对应分类/证据工具、融合、接受分类和拒识。真实标签不进入观察或在线事件，仅在训练奖励计算时使用。动作掩码阻止重复调用、不可用工具和超预算动作；Accept 与 Abstain 结束心拍任务。

主奖励为正确接受 +1、错误接受 −2、拒识 −0.3，每项工具调用扣除其成本，成本系数 λ=1。它是研究任务效用，并未根据医生偏好、患者结局或临床工作流校准。

## 第5章 自适应证据获取方法

DQN 使用两层 256 单元 ReLU 网络输出动作 Q 值，采用经验回放、epsilon-greedy、目标网络、Huber 损失与动作掩码。Double DQN 使用在线网络选择动作并由目标网络估值[4]。QR-DQN 以 50 个分位数近似动作回报分布，并使用 quantile Huber 损失[5]。推理阶段分别比较均值、低分位和 CVaR 动作规则，风险敏感训练与仅推理阶段改动作规则分开记录。随机种子为 42、123、2026、3407、9527。

## 第6章 正式实验与统计方法

研究分为 NSV 与 NSVF 两个标签空间。比较 LR、RF、CNN、CNN+RR 融合、多模型、全工具、随机工具、置信规则、贪心证据获取、监督效用策略，以及 DQN、Double DQN、QR-DQN、CVaR-QR-DQN 与 Expected-DP 参考。学习方法主结果覆盖五外层×五种子，固定基线覆盖五外层。

方法表中的均值按有效外层/种子配置计算，标准差表示这些配置间离散度，不是患者置信区间。患者配对统计按患者等权；同一患者内先汇总种子，再执行 Wilcoxon/配对 bootstrap 与联合 Holm 校正。患者区间不含种子不确定性。指标包括 Macro-F1、Balanced Accuracy、Coverage、Selective Risk、AURC、ECE、F 类召回/覆盖、工具调用、成本、回报和延迟。

## 第7章 主要结果

### 7.1 主结果

NSV 为 N/S/V，NSVF 为 N/S/V/F。“±”表示折与种子之间标准差；固定基线只有五个外层结果。F Recall 为被接受预测中的 F 召回，F Coverage 为 F 心拍的接受率。

表7-1 NSV 主要方法结果

| 方法 | NSV Macro-F1 | NSV 覆盖 | NSV 风险 |
|---|---|---|---|
| Fusion | 0.653 ± 0.088 | 1.000 | 0.149 |
| Supervised utility | 0.623 ± 0.129 | 0.945 | 0.141 |
| Greedy | 0.472 ± 0.179 | 0.227 | 0.170 |
| DQN | 0.641 ± 0.104 | 0.941 | 0.137 |
| Double DQN | 0.622 ± 0.118 | 0.936 | 0.160 |
| QR-DQN | 0.639 ± 0.110 | 0.878 | 0.136 |
| CVaR-QR-DQN | 0.536 ± 0.248 | 0.091 | 0.126 |

表7-2 NSVF 分类与覆盖结果

| 方法 | NSVF Macro-F1 | NSVF F Recall | NSVF F Coverage | NSVF 覆盖 | NSVF 风险 |
|---|---|---|---|---|---|
| Fusion | 0.443 ± 0.095 | 0.024 | 1.000 | 1.000 | 0.265 |
| Supervised utility | 0.470 ± 0.069 | 0.000 | 0.644 | 0.842 | 0.109 |
| Greedy | 0.350 ± 0.099 | 0.140 | 0.217 | 0.199 | 0.302 |
| DQN | 0.472 ± 0.065 | 0.037 | 0.639 | 0.701 | 0.201 |
| Double DQN | 0.467 ± 0.065 | 0.042 | 0.609 | 0.684 | 0.222 |
| QR-DQN | 0.446 ± 0.091 | 0.062 | 0.471 | 0.475 | 0.253 |
| CVaR-QR-DQN | 0.500 ± — | 0.000 | 0.000 | 0.005 | 0.000 |

表7-3 NSVF 工具成本与任务奖励

| 方法 | NSVF 工具成本 | NSVF 平均奖励 |
|---|---|---|
| Fusion | 0.150 | 0.055 |
| Supervised utility | 0.321 | 0.208 |
| Greedy | 0.306 | -0.463 |
| DQN | 0.241 | -0.055 |
| Double DQN | 0.216 | -0.054 |
| QR-DQN | 0.164 | -0.167 |
| CVaR-QR-DQN | 0.006 | -0.300 |


NSV 固定融合宏 F1 为 0.6529，DQN 为 0.6412，Double DQN 为 0.6217，QR-DQN 为 0.6389。主数据没有证明强化学习优于固定融合。NSVF 中，DQN 家族的风险、接受率和 F 类覆盖各有折衷；DQN 的总覆盖率 0.701、F Recall 0.037，仍然很低。

### 7.2 患者等权配对效用

差值为左侧方法减参照方法；置信区间及 p 值来自患者配对流程，p 值经过联合 Holm 校正。

表7-4 患者等权配对效用

| 比较 | 患者数 | 平均效用差 [95% CI] | Holm p |
|---|---|---|---|
| M_dqn − B04_Fusion | 37 | -0.148 [-0.332, 0.061] | 0.1291 |
| M_double_dqn − B04_Fusion | 37 | -0.164 [-0.396, 0.077] | 0.9635 |
| M_qr_dqn − B04_Fusion | 37 | -0.266 [-0.481, -0.033] | 0.2721 |
| M_dqn − B09_Greedy | 37 | 0.449 [0.247, 0.644] | 0.007425 |
| M_double_dqn − B09_Greedy | 37 | 0.433 [0.226, 0.636] | 0.02825 |
| M_qr_dqn − B09_Greedy | 37 | 0.330 [0.158, 0.504] | 0.07079 |
| M_dqn − B10_Supervised | 37 | -0.244 [-0.366, -0.131] | 0.008419 |
| M_double_dqn − B10_Supervised | 37 | -0.260 [-0.402, -0.131] | 0.003333 |
| M_qr_dqn − B10_Supervised | 37 | -0.363 [-0.486, -0.234] | 0.0003638 |


DQN/Double DQN 相对融合基线未达到多重校正显著差异；相对贪心策略的任务效用更高。相对监督效用策略，三种 RL 主方法的患者等权效用较低。该估计对应本研究自定义任务奖励，不代替临床效用、医生评价或患者结局。

## 第8章 消融、奖励和风险敏感性

完成 110 项消融重训、两项协议评价、210 个开发敏感性配置、50 个多折确认训练，以及 70 个风险训练任务。消融覆盖 RR、不一致性、信号质量、形态、成本惩罚、拒识、校准、预算、可用性和分类器/固定路径等条件。外层结果未用于选择奖励。详细逐项输出见结果目录。

NSVF CVaR-QR-DQN 的配置均值 Macro-F1=0.4997，但总体覆盖仅 0.0046、F 覆盖为 0、平均奖励 −0.3004。几乎所有心拍均被拒识；因此不能按高已接受 F1 或低已接受错误风险判为性能改进。

![图8-1 风险覆盖权衡](../../figures/rl_agent/v2/V2_Fig20.png)

## 第9章 外部迁移、扰动和成本变化

### 9.1 INCART 迁移

外部 INCART[8] 的 NSVF 共有 53,320 心拍和 10 个患者，使用单一固定外层患者切分。代表性配置如下。

表9-1 INCART 迁移配置

| 配置 | Macro-F1 | Balanced Accuracy | 覆盖 | 选择性风险 | F Recall |
|---|---|---|---|---|---|
| T01 frozen, zero target labels | 0.437 | 0.534 | 0.790 | 0.121 | 0.091 |
| T03 50 labels/class + 10k steps | 0.443 | 0.604 | 0.832 | 0.115 | 0.381 |
| T05 scratch, 200 labels/class + 25k steps | 0.433 | 0.515 | 0.673 | 0.166 | 0.077 |


T03 少样本配置在该固定患者组上的 F Recall 较高，但样本与患者数有限，不能推导随标注量单调提升或跨医院稳定泛化。

### 9.2 扰动与成本变化

对高斯噪声、基线漂移、工频噪声、局部缺失、RR 缺失及振幅变化开展固定协议扰动，共 140 个 NSVF 结果行。扰动结果按患者和方法相关的实验行解释，不将重复场景视为独立样本。

表9-2 NSVF 成本变化配置

| NSVF 成本组（成本倍率=1） | Macro-F1 | 覆盖 | 风险 | 平均成本 | 平均奖励 |
|---|---|---|---|---|---|
| Target fine-tuned | 0.429 | 0.878 | 0.131 | 0.184 | 0.308 |
| Target scratch | 0.420 | 0.949 | 0.202 | 0.227 | 0.132 |
| Cost-blind random | 0.380 | 0.736 | 0.274 | 0.229 | -0.068 |


目标数据微调组在该小规模外部比较中有较高平均奖励，但不足以支持一般化成本自适应结论。

![图9-1 NSV与NSVF扰动下的宏F1](../../figures/rl_agent/v2/V2_Fig45.png)

## 第10章 策略知识、表示与干预

动作一致性、完整路径一致性及转移相似度显示跨种子差异。Double DQN h2 对 RR 效用的探针虽有较高 AUROC，但原始观察已含 RR 信息，h2 相对 raw 的增量没有稳定改善。预声明探针/干预稳定性门槛在种子与折层面均为 0/5 通过，因此干预仅作探索分析，不能声称发现稳定的因果策略概念。

表10-1 策略行为一致性

| 协议 | 动作一致率 | 转移相似度 |
|---|---|---|
| NSV | 0.325 | 0.498 |
| NSVF | 0.384 | 0.464 |

表10-2 隐藏表示与干预门槛

| 协议 | h2 RR AUROC | 相对 raw 增量 | 干预门槛 |
|---|---|---|---|
| NSV | 0.952 | 0.001 | criterion not met (0/5 seed; 0/5 fold gates) |
| NSVF | 0.930 | -0.004 | criterion not met (0/5 seed; 0/5 fold gates) |

表10-3 描述性迁移结果

| 协议 | 零样本 F1 | 少样本 F1 | 迁移效率 |
|---|---|---|---|
| NSV | 0.569 | 0.560 | not established |
| NSVF | 0.437 | 0.443 | not established |


![图10-1 类别条件工具转移矩阵](../../figures/rl_agent/v2/V2_Fig32.png)

![图10-2 策略表示的线性CKA相似度](../../figures/rl_agent/v2/V2_Fig35.png)

## 第11章 Agent 系统和 LLM 固定任务

### 11.1 系统分工与评价口径

LLM 负责理解自然语言任务与组织证据报告，ECG 工具负责真实信号分析和分类推理；Hybrid 的后续动作由冻结 RL 策略选择。任务解析、动作选择、证据汇总、报告生成与多轮更新分别绑定实际 Pydantic Schema。工具成功后将结果写入事实登记表，报告中的数值关联当前任务的 fact_id，并由后端核对来源、字段、类别、单位和数值。

系统分别记录工作流完成、任务要求满足、工具完成、分类完成、报告完成、Schema 有效、证据有效和数值一致。工作流结束不意味着满足全部指定工具与报告要求；完成分类也不意味着分类正确。八类任务为单拍分析、模型比较、RR 分析、模型冲突、多轮更新、报告、预算约束和轨迹回放。

### 11.2 初版冻结任务结果

初版 40 项固定类别循环 ECG 任务由 Rule、LLM、DQN、QR-DQN、Hybrid 各执行 8 项，要求满足结构化输出、数值依据或指定工具路径。保留该版本的原始协议、评价和失败行，后续工程修复不回写原结果。

表11-1 初版冻结任务

| 方法 | 工作流完成 | 满足任务要求 |
|---|---|---|
| DQN | 8/8 | 5/8 |
| Hybrid | 2/8 | 2/8 |
| LLM | 5/8 | 5/8 |
| QR-DQN | 8/8 | 5/8 |
| Rule | 8/8 | 5/8 |


总计 31/40 项工作流完成、22/40 项满足任务要求，9 项工作流失败。其余已结束但未满足要求的任务仍保留在任务成功率分母中。LLM 工作流完成 5/8，Hybrid 完成 2/8。错误包括 Schema 字段或阶段不匹配、报告未引用真实数值以及 JSON 不完整。历史格式错误缺少原始响应和 finish_reason，不能确认其是否由输出 Token 截断造成。使用记录为 39 次 API 请求，其中基准前 smoke 2 次、基准新增 37 次；当时新增授权上限为 38 次。

### 11.3 GPT / DS 完整 ECG 基准

2026 年 12 月 8 日采用统一 V3 工程协议，对 DS 与 GPT 接口开展固定任务比较。DS 使用接口模型名 deepseek-v4-pro，表中简称 DS Pro；GPT 使用接口模型名 gpt-6.1-sol 与 gpt-6.2-sol，分别简称 GPT 6.1、GPT 6.2。名称由服务自报，未独立核实底层模型身份。系统接入可选择 GPT 或 DS，实际地址与模型 ID 通过本机配置提供，密钥不进入论文或公开结果。

每种模型配置执行 LLM、Hybrid 各 8 项，共 48 项任务。使用 NSVF 外层 fold0 的同 4 个类别循环心拍、相同工具、成本和预算；多轮任务继承上一轮同一心拍及有效证据。Hybrid 使用冻结的 fold0、seed42 DQN。四个心拍来自公开数据，接口仅接收已授权的任务上下文与派生证据。失败任务保留在分母中，平均端到端延迟包含该配置的全部 8 项任务，请求数包含重试。

表11-2 GPT / DS 完整 ECG 基准

| 模型配置 | 模式 | 工作流完成 | 任务满足 | 平均延迟（s） | 请求数 |
|---|---|---|---|---|---|
| DS Pro | LLM | 7/8 | 7/8 | 21.83 | 51 |
| DS Pro | Hybrid | 8/8 | 8/8 | 12.89 | 16 |
| GPT 6.1 | LLM | 8/8 | 8/8 | 43.02 | 58 |
| GPT 6.1 | Hybrid | 8/8 | 8/8 | 14.68 | 16 |
| GPT 6.2 | LLM | 8/8 | 8/8 | 46.58 | 63 |
| GPT 6.2 | Hybrid | 8/8 | 8/8 | 13.68 | 16 |


完整基准共有 215 个生成操作，每个操作表示一个阶段生成目标及其可能重试；212/215 首次生成成功，3 个操作发生重试，其中 2 个恢复成功，最终 214/215 个操作成功。实际发送 220 次生成请求。任务层面工作流完成和任务要求满足均为 47/48；操作层面与任务层面的分母不同，不能混用。

DS 的 LLM RR 任务在成功执行 ANALYZE_RR 后，连续 3 次再次选择已完成工具，最终未恢复。GPT 6.1 的重复 RR 操作前两次被拒绝，第 3 次恢复，任务最终通过。DS 另有一次报告在摘要中写入未引用的近似数值 1.79，被语义校验拒绝，第二次生成通过。上述错误均保留首次响应与重试计数。Schema 通过仍可能出现语义失败，不能以 JSON 格式正确替代事实和动作合法性检查。

三种 Hybrid 配置均满足 8/8 项任务要求，但按 DS Pro、GPT 6.1、GPT 6.2 顺序，其已接受心拍错误计数分别为 4/8、5/8、4/8。任务满足不等于分类正确；这些计数反复使用同 4 个心拍，不能作为独立患者准确率，也不足以对模型作临床性能排名。

### 11.4 动作契约修复与独立定向复测

重复工具的根因是 ActionSchema 的枚举仍包含全部 9 个动作，与当前动作掩码的合法集合不一致；Validator 已正确拒绝重复动作。V3.1 按当前状态生成合法动作枚举子集，同时明确已执行工具与尚未满足的工具要求，继续保持严格字段和语义校验。另一个独立计数问题是工具完成标志到决策终止才赋值，后续动作失败会使已完成 RR 目标被误记。现改为每项真实工具成功后立即更新完成状态，保留后续失败之前的有效结果。

修复不改变分类器、RL 权重、患者分区、工具成本或历史评价。定向复测仅覆盖每种模型配置的 RR、冲突和同拍多轮三项 LLM 任务，共 9 项；不把它与原 48 项合并为新完整基准，也不以复测覆盖首轮失败。

表11-3 V3.1 独立定向复测

| 模型配置 | 工作流完成 | 任务满足 | 平均延迟（s） |
|---|---|---|---|
| DS Pro | 3/3 | 3/3 | 16.15 |
| GPT 6.1 | 3/3 | 3/3 | 38.46 |
| GPT 6.2 | 3/3 | 3/3 | 40.28 |


定向复测的 51 个生成操作均首次成功，共发送 51 次请求。80 项关联 Python 回归和 4 项浏览器验收通过，属于工程验收结果，不计入真实 API 任务分母。原始 40 项评价及主科研统计输入的哈希校验保持一致。

### 11.5 合成检查、预算与证据范围

此前 24 项合成检查全部满足结构化契约，消耗 48 次请求；未使用患者数据、未执行真实分类，不统计为 ECG 任务成功。完整 ECG 基准和定向复测共用 360 次请求硬上限，实际使用 271 次。加上独立合成检查，本轮新增生成请求共 319 次，Prompt 与 Completion Token 合计 1,325,365。未取得可核验费率或账单，API 金额未知；API 费用与 RL 中的工具成本分开记录。

每次请求与重试在发送前预留共享预算，记录响应、finish_reason、Token、耗时、Schema 和语义校验结果；报告失败时保留已完成分类、工具和证据的独立状态。公开结果见 results/rl_agent/publication/api_benchmark_summary.json，失败与修复说明见 docs/engineering/GPT_DS_API_BENCHMARK.md；逐请求原文与服务审计保存在本机独立实验记录中。本次比较只支持固定小样本工程任务的可执行性结论，不建立患者层面泛化、报告临床质量或因果改进结论。

## 第12章 讨论、限制和结论

### 12.1 发现

1. RL 在该离线证据获取任务上可较贪心策略取得较高患者等权效用，但未证明相对融合或监督强基线的优势。
2. F 类数据保留在缓存中，策略评价却仍呈现低 F Recall 与覆盖不均，长尾问题没有解决。
3. 风险敏感动作规则可能转向几乎全拒识；风险必须与覆盖、类别覆盖、奖励和成本共同报告。
4. 外部 INCART、扰动和成本试验支持工程可行性探索，不构成多中心泛化。
5. 一致性、增量探针与干预没有通过稳定性判据；策略知识未获确认。
6. 初版 40 项任务中工作流完成 31 项、任务要求满足 22 项；统一 V3 协议的 GPT / DS 完整基准为 47/48 项满足要求，V3.1 独立定向复测为 9/9。工程执行结果有所改善，但版本、协议与任务范围不同，不能解释为临床性能或患者泛化提升。

### 12.2 局限

数据来自公开回顾性数据库；F 类稀少且患者间极不均衡；当前实验使用参考标注切拍，不评估在线 R 峰检测误差；INCART 仅 10 名患者和一个外层切分。配对区间不包含种子不确定性。奖励没有进行临床效用校准。极低覆盖的选择性指标不能解释为安全性提升。LLM 研究保留初版 40 项结果，新增完整比较仅反复使用 4 个心拍完成 48 项任务，另有 9 项定向复测；任务间相关且未构成独立患者样本。接口模型身份未经独立核实，尚未评估医生认可度或临床报告质量。研究不包括前瞻性队列、医生对照、多中心复现或患者结局。

### 12.3 结论

本轮完成患者组隔离的 NSV/NSVF 研究框架与可复算工件。DQN/Double DQN 相对贪心策略显示有限的患者等权任务效用优势，但没有证据支持优于强融合或监督基线；F 类识别仍弱，CVaR 条件存在近全拒识。GPT / DS 的结构化任务与证据链在固定工程套件上可执行，动作契约修复通过了独立定向复测。当前结论仅支持继续改进研究原型，不支持临床部署或临床性能主张。

## 参考文献

[1] Moody G B, Mark R G. The impact of the MIT-BIH Arrhythmia Database. IEEE Engineering in Medicine and Biology Magazine, 2001, 20(3):45–50. doi:10.1109/51.932724. 数据版本参见 PhysioNet MIT-BIH Arrhythmia Database v1.0.0.

[2] Hannun A Y, Rajpurkar P, Haghpanahi M, et al. Cardiologist-level arrhythmia detection and classification in ambulatory electrocardiograms using a deep neural network. Nature Medicine, 2019. doi:10.1038/s41591-018-0268-3.

[3] Janisch J, Pevný T, Lisý V. Classification with Costly Features using Deep Reinforcement Learning. arXiv:1711.07364, 2017.

[4] van Hasselt H, Guez A, Silver D. Deep Reinforcement Learning with Double Q-learning. arXiv:1509.06461, 2015.

[5] Dabney W, Rowland M, Bellemare M G, et al. Distributional Reinforcement Learning with Quantile Regression. arXiv:1710.10044, 2017.

[6] Geifman Y, El-Yaniv R. Selective Classification for Deep Neural Networks. arXiv:1705.08500, 2017.

[7] ECG-Agent. arXiv:2601.20323, 2026. 本文仅使用本地参考索引标记已核验摘要页的系统研究背景。

[8] INCART Database. PhysioNet, v1.0.0.

## 附录 版本与复现说明

本稿为 MedArtIntel V7 Round2 研究稿，包含 Agent V3.1 联调更新。RL 实验截止于 2026 年 12 月 7 日，API 实验与文稿内容更新于 2026 年 12 月 8 日；研究为回顾性方法学研究，不构成临床验证或诊疗建议。

论文数值来自已保存的科研工件和原始评价记录。GPT / DS 的完整基准、定向复测和合成检查分别保留实验范围及分母；原始失败、患者划分和主科研输入保持。研究材料见 docs/rl_agent/EXPERIMENT_REPRODUCTION_GUIDE.md；公开 API 指标见 results/rl_agent/publication/api_benchmark_summary.json。

本文沿用 V6 课程论文的学校封面、目录、字体、图表样式和页码规则。原 V6 文稿保留，V7 在独立文件中交付。

## 致谢

感谢公开数据库和开源软件的维护者为课程实验提供数据与工具基础。相关数据、方法和软件的贡献按照实际来源标注，不将其列为本文原创算法。
