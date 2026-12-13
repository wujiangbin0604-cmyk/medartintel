# MedArtIntel 错误知识库

开始新开发任务前读取本文件和 AGENT_DEVELOPMENT_RULES.md。工程修复版本为 agent-v3；历史研究版本仍为 nested_v2。

| Error ID | 错误/模块 | 根因或证据结论 | 受影响任务 | 修复与回归 |
|---|---|---|---|---|
| LLM-001 | Task/Report Schema 混用；provider_v2 | 原消息构建把此前 assistant 的执行报告结构作为新阶段示例。最小复现确认跨阶段消息继承；历史原始响应未留存，不能断言它是所有历史错配的唯一原因 | LLM multi_turn、Hybrid rr | 阶段枚举绑定实际Pydantic Schema；上下文仅以受限状态数据进入user payload。test_task_report_schema_isolation / test_stage_context_isolation |
| LLM-002 | JSON未闭合或缺分隔符；provider_v2 | 原实现直接json.loads且忽略finish_reason，统一512输出上限。历史4次格式错误没有原始响应/finish_reason，因此截断原因未证实 | Hybrid multi_turn/report/budget/trace | finish_reason→完整性→JSON→Schema→语义校验；独立阶段token预算；保存原文/位置/usage。test_truncated_json_response等 |
| LLM-003 | Report must cite an actual numeric fact | Prompt给出空claims示例且语义错误发生在调用恢复机制之外；没有唯一字段/单位/任务绑定 | LLM single_beat/trace，Hybrid single_beat | Fact Registry、fact_id/task/evidence/field/unit、后端数字格式；错误反馈重生成。test_report_requires_numeric_fact等 |
| LLM-004 | LLM失败审计信息不足；provider_v2 | usage仅保存请求摘要和用量，不保存原文与结束原因 | 所有失败类型 | V3每次请求独立JSON审计；test_failed_response_metadata |
| AGENT-005 | 整体Failed覆盖了阶段成功 | 原任务只有全局状态，报告失败时缺少独立分类/报告完成标记；原分类结果实际仍保存在report中 | 所有报告失败任务、评测分母 | 八个完成标志、阶段状态/耗时、task-specific门控；test_report_failure_preserves_decision / test_failed_task_accounting |
| EVAL-006 | 非LLM方法报告/多轮要求缺少统一实现 | 原评测report/trace依赖llm_summary，multi_turn限定LLM模式；规则方法即使已分类仍无法满足完整系统要求 | Rule/DQN/QR-DQN report/trace/multi_turn | 确定性同契约报告、同目标心拍上下文、统一task_kind/分母。新结果只记录为本地完整系统集成，不改旧基准 |
| BUDGET-007 | Windows并发预算锁PermissionError | 独占创建锁文件在Windows竞争时可抛PermissionError而非FileExistsError；新回归重现 | 并发请求预算 | 同时处理两种竞争异常，超时失败关闭，跨实例共享文件账本。test_request_budget_enforcement |

完整旧失败记录：results/rl_agent/llm_v3/original_failures.json。
复现修复前3失败：results/rl_agent/llm_v3/before.log / before.xml。
九类恢复回放：results/rl_agent/llm_v3/historical_replay/evaluation.json，标记为“由错误签名重建的本地输入”，不是历史原始响应，也不是新真实API性能。

所有修复当前未提交；基线Commit SHA：67f61f17d8d1160f90fd168fe4c5e07598c951bd。


## 2026-12-08 完整API重跑新增错误

- LLM-008：DeepSeek在已执行RR后重复选择RR。实际ActionSchema仍包含被mask禁用的动作；修复为当前状态合法枚举子集，并明确已执行工具。永久测试：test_action_schema_excludes_executed_tools、test_repeat_tool_response_recovers_with_narrowed_schema。原始请求和失败在完整ECG基准中保留；修复结果在独立V3.1目录。
- AGENT-009：工具完成标记延后到终止才记录，导致后续动作失败时已完成工具被误计。修复为真实工具成功后立即更新。永久测试：test_failed_next_action_preserves_completed_tool_goal。
- 计数与完整结果见API_RERUN_20261208_REPORT.md；工作区未提交，基线commit保持67f61f17d8d1160f90fd168fe4c5e07598c951bd。


## 2026-12-08 论文 V6 版式修复

- DOC-010：前次 V7 空白文档构建未沿用 V6 课程论文格式。改为在保留的 V6 包中更新正文；styles.xml、封面资源、56 个保留部件和三节几何保持。回归：paper/tools/check_v7_course_format.py 的包、封面、页面与目录门控。
- DOC-011：用首个存在 rPr 的 run 作为普通文本样式，会误取后面的引用上标。改为选择首个实际文本 run；引用字符属性单独应用。817 个普通 run 与实际 PDF SimSun 12 pt 校验通过，小字号故障副本被拒绝。
- DOC-012：Word 保存会重编号图片文件和关系，按目标文件名映射会命中 V6 旧图片。改用图片内容 SHA256 与独立新增文件名，保留所有原媒体；5 幅嵌入图与科研源 PNG 一致，旧图替换故障副本被拒绝。
- 验收与复现：paper/review/v7_v6_format_20261208.md。API 新增请求数 0；原 V6、原科研输入与历史失败不变。


## 2026-12-10 ENV-013: legacy V6 runtime incorrectly accepted for current RL application

Root cause: deploy/local.py checked saved-model versions but omitted the mandatory gymnasium==1.4.0 dependency. A V6 environment returned ready=True while importing the latest application failed with ModuleNotFoundError: gymnasium. The declared runtime requirements already contain the package. Added its exact version to the startup dependency gate. Regression: tests/test_local_runtime_dependencies.py covers missing, incompatible and pinned versions. Before: 2 failed, 1 passed. After and complete regression commands/results are recorded in the separate 2026-12-10 verification report. No model, data split, research outcome or validation threshold changed; no live API requests used.


## 2026-12-10 final verification evidence

2026年12月10日的环境、失败、复验与发布范围统一见 [验证记录](../../GITHUB_READINESS_CHECK_20261210.md)。

## 2026-12-13 · MERGE-014

| 模块 | 复现条件与根因 | 修复及回归 |
|---|---|---|
| 首页、Agent 和经验回放 | 仅取一份工作区会遗漏另一份路由。移动项目后外部轨迹和推理缓存不可用 | 合并两端路由，使用仓库内已验证的结果和独立任务目录。`tests/test_merge.py` 和 `web/frontend/tests/agent-merge.spec.ts` |
| 增量发布 | 前端分包名称改变，旧清单引用过期文件。打包漏掉推理输入 | 同步分发静态产物和新清单，仅允许补齐清单指定的冻结推理输入。已有不同内容时中止。见 `deploy/update/tests/` |
| 经验发现 | 独立重试可能绕开 Agent 预算 | 各次发送前共用账本预留额度，传输失败保守结算，无授权不发送。见 `test_discovery_retries_share_the_agent_budget` |

修复提交 `e41dea831ba904a6d15f4dd66377092f860db9f1`。实际外部大模型请求 0 次。复现过程和前后结果见[修复记录](ERROR_FIX_HISTORY.md)。

## 2026-12-14 · UI-015

新首页绕过原布局后，位于旧布局内的首次引导不会挂载。应在公共布局按入口路由渲染一次，保留深链接和已完成用户的原行为。通过 `web/frontend/tests/welcome-onboarding.spec.ts` 在未写入欢迎状态的独立浏览器中验证首次访问、关闭、重开、返回和教程。修复提交 `bb5a710ae4ed6a216ab9ec310b3a34eda39f6d17`，结果见[回归矩阵](REGRESSION_TEST_MATRIX.md#ui-015)。
