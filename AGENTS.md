# MedArtIntel development instructions

Before every new task, read:
1. docs/engineering/AGENT_DEVELOPMENT_RULES.md
2. docs/engineering/ERROR_KNOWLEDGE_BASE.md
3. docs/engineering/REGRESSION_TEST_MATRIX.md

Apply the user's 15 rules to Agent, LLM, RL, backend, experiments and frontend work.
Fix root causes; preserve strict validation and historical protocols/results. Add regression tests for observed errors.
Actual Pydantic schemas are the only source of structured contracts. Regenerate frontend types and JSON schemas with:
python -B -m src.rl_agent.experiments.export_agent_contracts

Keep real API calls, local mocks and reconstructed historical error replays in separate result directories.
Every external request and retry must reserve the shared request/token/cost/time budget before sending.
Do not infer fresh request authorization from available credentials or a configured quota.
Never print credentials or archive .env files.
V3 implementation and evidence live in results/rl_agent/llm_v3; never overwrite Round2's original llm/evaluation.json.
Record exact test commands, failures, fixes and actual verification results in docs/engineering.


## Research Writing Standards

1. 使用客观科研语言，陈述科学问题、方法和可核验结果。
2. 使用实验结果代替自证式说明，保留比较对象和实验分母。
3. 公开页面移除开发指令、助手对话和交付过程；历史记录置于专题文档。
4. 同一研究边界只在适当位置说明，避免逐卡重复。
5. 研究局限集中在对应实验的 Limitations 或讨论章节。
6. 保留负面结果、失败案例、稀有类别支持及外部验证边界。
7. 不虚构数据、指标、引用、实验完成状态或科研贡献。
8. README 保持 3,000–4,000 字符，建议不超过 150 行。
9. 历史记录与当前项目介绍分离，冻结/提交论文不得直接覆盖。
10. 相同内容使用唯一权威文档；分发镜像须注明来源和同步方式。
11. 用户可见文案与内部安全约束分离；保持工具约束、事实校验和 API 契约。
12. 发布前复查文档冗余、相对链接、图片及实验引用。

实验结果、模型、原始数据、报告证据及摘要清单按冻结工件管理。文字修订使用独立稿；修改前后比较哈希。验证入口参见 docs/engineering/REGRESSION_TEST_MATRIX.md；不得把历史测试记录作为当前运行结果。
