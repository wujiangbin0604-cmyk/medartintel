# Phase 3–7 完成矩阵：Round2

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
