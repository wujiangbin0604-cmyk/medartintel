# ECG-AI — 心电分类与科研 Agent

ECG-AI 面向 MIT-BIH 心律失常识别，整合波形分类、RR 节律特征、选择性分类、强化学习和大语言模型研究 Agent。平台以患者独立评价组织实验，连接预算约束工具选择、交互分析与结构化证据报告，支持从原始心拍到策略决策的研究追溯。

## 综合研究论文

唯一正式课程提交版为 [V7格式终稿 Word](paper/final/ECG_AI_综合科研版V7_格式终稿.docx)、[PDF](paper/final/ECG_AI_综合科研版V7_格式终稿.pdf)与[本轮格式审计](docs/final_submission/PAPER_FORMAT_AUDIT.md)。按福州大学规范修订，保留V6课程封面和交替页眉；原V7、[V6历史版](PAPER_V6.md)及V1–V5保持冻结。[论文索引](PAPER_V7.md)提供原稿、科学证据和复现资料。

## 科研问题

心拍形态与历史节律如何共同影响跨患者分类？在类别不平衡、稀有类别支持有限和工具成本约束下，何时继续获取证据、接受分类或主动拒识？LLM 与 RL 如何在统一协议下协同理解任务、选择工具和组织报告？

## 核心研究贡献

- **患者独立分类**：建立 Logistic Regression、Random Forest 与 1D-CNN 基线，保存标签映射、患者划分、逐拍预测和错误分析。
- **波形与节律融合**：使用 7 维历史 RR 特征及缺失掩码，在统一预算下比较 CNN、RR-only、融合及打乱 RR 四种模型。
- **选择性分类评价**：隔离拟合、早停、校准与外层患者，同时报告覆盖率、接受样本性能、拒识情况及类别支持。
- **预算约束工具选择**：比较规则、贪心、监督效用与 DQN、Double DQN、QR-DQN 等策略，分析分类、成本、奖励及风险的权衡。
- **LLM 与 RL 协同**：LLM 解析任务和组织报告，Hybrid 模式由冻结 RL 策略选择动作；后端事实注册表绑定工具证据、单位、数值与任务来源。

## 系统架构

React / Umi、Ant Design 与 ECharts 提供波形、模型比较和研究界面；FastAPI / PyTorch 连接冻结模型、ECG 工具和策略。决策控制器管理动作掩码、预算和终止状态，SSE 保存可回放轨迹，报告引用经过校验的结构化事实。

`/agent` 提供智能心电工作台，`/rl-lab` 管理策略训练记录，`/agent-lab` 展示研究结果；`/rhythm-lab`、数据浏览、预测、图库与 Heartbeat Hunter 提供专题入口。[系统架构](docs/rl_agent/ARCHITECTURE.md)和[API文档](docs/rl_agent/API_DOCUMENTATION.md)说明组件与接口。

## 数据与实验方法

MIT-BIH 原库含 48 条记录；分类实验使用排除起搏记录后的 44 条记录、43 个患者组，201/202 合并。原划分为 31/6/6 个训练/验证/测试患者组，已探索的 100、200 固定在训练集。研究扩展使用原训练与验证组成的 37 个开发患者组、86,286 拍；N/S/V/F 支持分别为 77,290/2,751/5,816/429，F 类来自 14 个患者组。

253 点单导联窗口采用离线双向滤波并依赖专家心拍定位。特征处理和标准化在拟合患者内确定。节律实验完成 5 外层折 × 3 种子 × 4 模型共 60 组训练；RL 研究对 NSV、NSVF 分别进行 5 外层 × 3 内层患者交叉拟合，RL 使用 5 个种子。外层患者与拟合、选型及校准隔离，详情见[数据协议](docs/rl_agent/DATA_PROTOCOL.md)与[患者分组](docs/rl_agent/PATIENT_SPLIT_PROTOCOL_V2.md)。

## 主要研究结果

节律研究按每个种子合并外层预测，表中为三个种子的均值与样本标准差：

|模型|OOF Macro-F1|Balanced Accuracy|
|---|---:|---:|
|CNN|0.3584 ± 0.0259|0.4682 ± 0.0451|
|RR-only|0.3754 ± 0.0030|0.4039 ± 0.0068|
|波形＋RR 融合|0.4628 ± 0.0230|0.5720 ± 0.0705|
|打乱 RR 对照|0.3530 ± 0.0147|0.4447 ± 0.0438|

融合的 S 类 Precision 提高伴随平均 Recall 从 0.4514 降至 0.4060；F 类 F1 为 0.0357。F 类 84.38% 心拍来自同一患者，拒识后全体 F 类分母 Recall 为 0.0047（最大分数代理）。[完整研究报告](research_extensions/INNOVATION_REPORT.md)保留逐类、患者与种子结果。

RL 第二轮 NSVF 结果如下；Macro-F1 针对接受心拍，各方法接受集合不同。数值按外层折与种子运行取均值；固定基线 5 次、RL 25 次，±为运行间样本标准差，重复种子共享患者。

DQN接受Macro-F1为0.4722、总覆盖率0.7012、平均工具成本0.2415；固定Fusion对应0.4426、1.0000和0.1500。接受集合不同，须结合全体分母召回解释。完整方法表及逐类结果见论文第6章与正式运行表。

患者等权任务效用中，DQN 相对 Greedy 差值为 +0.449（95% CI 0.247–0.644，Holm p=0.0074），相对 Fusion 为 −0.148（−0.332–0.061，p=0.129）；当前实验未显示 RL 相对强融合或监督基线的性能优势。CVaR-QR-DQN 的条件性 Macro-F1 为 0.4997，仅 1/25 次运行有接受样本，平均覆盖率 0.0046、F 覆盖率 0，评价受极低覆盖率限制。

F 类外层支持为 366/18/18/12/15。INCART目标域32名患者按8/6/4/4/10分为适配、策略训练、验证、校准和留出评价；最终评价10名患者、53,320拍，仅使用单个源外层，T01 Macro-F1=0.437，50 标签/类预算、10,000步策略微调 T03=0.443（该行感知模型冻结，实际基础分类器标签用量为0），外推范围受患者支持限制。策略知识分析的预声明稳定性准则为 0/5 种子、0/5 外层通过，行为经验补充完成20项源种子/阶段提取，10候选、0激活，同阶段未达到跨3种子的功能重复判据；共享8发现患者并复用6验证患者，精确检验分辨率受限。历史混合策略任务31/40完成；后续48项接口与48项共享研究各按自己的分母报告。[科研总报告](docs/rl_agent/FINAL_RESEARCH_REPORT.md)与[原始运行表](results/rl_agent/formal_summary/method_outer_seed.csv)提供完整证据。

## 快速启动

完整下载仓库后，在 Python 3.12 环境执行：

```bash
python -m pip install -r requirements-rl.txt
python -m uvicorn web.backend.production:app --host 127.0.0.1 --port 8000
```

打开[交互首页](http://127.0.0.1:8000/)，通过顶部导航进入[智能心电 Agent](http://127.0.0.1:8000/agent)。心拍分析、模型分歧回放读取真实历史信号。右上角「全部功能」可进入强化学习、Agent 科研和[经验认知实验室](http://127.0.0.1:8000/experience-lab)。仓库包含前端构建、原始 ECG、冻结模型及页面运行资产。Windows 启动器、Linux、Docker 与环境诊断统一见[本地部署](DEPLOY_LOCAL.md)；GPT、DeepSeek 和其他兼容服务的配置见 [Agent 使用指南](docs/rl_agent/USER_GUIDE.md)。

## 科研文档、引用与许可

[复现指南](docs/rl_agent/EXPERIMENT_REPRODUCTION_GUIDE.md)、[图表目录](docs/rl_agent/FIGURE_CATALOG.md)和[论文入口](paper/README.md)连接方法、统计与冻结提交版。历史开发、论文修订及部署故障集中于[历史记录](docs/archive/README.md)，当前操作使用上述指南。

平台用于心电算法研究与教学。输出为研究模型结果，医疗决策需由专业人员结合完整临床资料作出；外部、多中心和前瞻性验证尚待开展。

数据许可与引用遵循 [MIT-BIH 官方说明](https://physionet.org/content/mitdb/1.0.0/)。数据引用：Moody GB, Mark RG. *The impact of the MIT-BIH Arrhythmia Database*. 2001，doi:10.1109/51.932724。仓库尚未提供统一代码许可证，使用或再分发前需确认相应权限。

[论文展示](http://127.0.0.1:8000/paper)、[提交清单](paper/SUBMISSION_MANIFEST.json)、[本轮验收](docs/final_submission/FINAL_ACCEPTANCE_REPORT.md)和[复现整改](REPRODUCIBILITY_AUDIT.md)提供当前入口。许可范围见[授权说明](LICENSE_SCOPE.md)，原创代码MIT与原创模型素材再分发已由作者确认。
