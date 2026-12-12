# Round2 最终验收与研究边界

**研究版本：** Round2 / nested_v2
**实验快照：** 2026-12-07；**交付：** 2026-12-08

## 总体判断

患者组交叉拟合研究、机器可复算统计、论文和系统原型回归达到 Round2 研究交付验收。真实 LLM 任务能力部分通过。验证范围为回顾性方法研究与系统原型；临床验证及医疗器械评价尚待开展。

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

- Python：30 passed，0 failed；JUnit XML 为 results/rl_agent/validation/python-tests.xml。
- Playwright：18 passed，0 failed；覆盖 Agent、RL/节律实验室、Heartbeat Hunter 和 8 个目标路由；结果为 results/rl_agent/validation/browser.json。
- 八个页面截图位于 results/rl_agent/validation/screenshots/round2-routes/。
- TypeScript 类型检查与 Umi 生产构建均 Passed；final_status.json 保存版本与结果。
- 论文 DOCX/PDF 完成；PDF 11 页，包含 5 张论文图。Round2 figures 47/47 Completed。
- 独立统计复算：results/rl_agent/validation/research_recomputation.json。
- 发布包校验：releases/v7_round2/delivery.json、SHA256 sidecar 与包内 V7_DELIVERY_MANIFEST.json；ZIP 不包含 .env。

## 发布边界

紧凑发布快照保留所有最终统计表、基线/策略结果、最佳模型权重、源代码和完整验收文件；排除可从原始数据重建的逐样本 NPZ/GZIP 缓存，以及 resume/last/step 训练中间检查点。Full 包含数据目录，Server_Update 要求兼容 V6 主包。

没有前瞻性数据、医生对照、多中心验证或临床效用校准。不要将研究原型标记为已完成临床验证。
