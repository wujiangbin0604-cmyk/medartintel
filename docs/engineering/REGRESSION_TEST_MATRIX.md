# 永久回归测试矩阵

| 规则/错误 | 永久回归 | 目标 |
|---|---|---|
| 数值事实必需 | test_report_requires_numeric_fact | 有可用事实时空claims必须失败 |
| 报告claims必需 | test_report_claims_required | 不允许缺失字段 |
| 任务summary必需 | test_task_summary_required | 不允许缺失字段 |
| 任务intent必需 | test_task_intent_required | 不允许缺失字段 |
| 禁止额外字段 | test_schema_rejects_extra_fields | 六类schema均extra=forbid |
| 阶段隔离 | test_task_report_schema_isolation / test_stage_context_isolation | 不把执行报告作为TaskSchema或assistant示例 |
| 截断 | test_truncated_json_response | 即便JSON看似完整，length也不能成功 |
| 未闭合字符串 | test_unterminated_json_string | 完整性检查 |
| 缺分隔符 | test_missing_json_delimiter | 保存语法位置 |
| finish reason | test_finish_reason_handling | 拒绝未知/length/filter/tool_calls |
| 流式拼接 | test_streamed_response_integrity | 收齐后解析；缺DONE失败 |
| Fact ID | test_numeric_fact_reference | 只允许当前已获取事实 |
| 百分比 | test_numeric_percentage_conversion | 统一格式与单位 |
| 来源 | test_evidence_provenance | 拒绝跨任务/错误证据ID |
| 类别/单位 | test_unit_and_class_index | 数值不能换类或换单位 |
| 多轮 | test_multi_turn_context / test_hybrid_end_to_end | 继承同一心拍的有效状态 |
| Hybrid完整链 | test_hybrid_end_to_end | 真实本地工具+模拟LLM的解析→策略→报告 |
| 请求预算 | test_request_budget_enforcement | 多实例并发不超额 |
| token/费用/时间 | test_token_cost_deadline_budget | 限额不足时发送前阻断 |
| 失败分母 | test_failed_task_accounting | 报告失败不抹去分类成功，失败仍入分母 |
| 八类任务 | test_task_requirement_validation | 每类独立检查 |
| 恢复 | test_semantic_recovery_preserves_first_error | 失败记录保留，成功归于重试 |
| 恢复授权 | test_retry_budget_stops_before_request | 预算耗尽后不发额外请求 |
| 报告失败分类保留 | test_report_failure_preserves_decision | 分类/工具/轨迹仍可查询 |
| 失败原文审计 | test_failed_response_metadata | 保存raw_response/finish_reason |

复现命令：
    python -B -m pytest tests/agent/test_llm_reproduction.py tests/agent/test_llm_contracts.py tests/agent/test_hybrid_v3.py -q

关联回归：
    python -B -m pytest tests/agent tests/rl_agent -q

Schema导出：
    python -B -m src.rl_agent.experiments.export_agent_contracts

所有Provider单元与集成测试使用本地模拟传输，不消耗真实API额度。


## 本轮实际验收

Python关联回归：72 passed，0 failures。浏览器：4 passed。TypeScript与生产构建Passed。

完整证据：docs/engineering/V3_ACCEPTANCE.json；results/rl_agent/llm_v3/related_regression.xml、browser.json。

## V3.1新增永久回归

- test_action_schema_excludes_executed_tools：当前Schema不得包含已执行工具。
- test_repeat_tool_response_recovers_with_narrowed_schema：实际重复RR响应被拒绝，按原掩码重生成，保留首错。
- test_failed_next_action_preserves_completed_tool_goal：后续动作失败仍保留工具成功状态。
- test_failed_action_calls_count_from_shared_ledger：失败动作API请求不漏出分母。

本轮最终关联回归80 passed；浏览器4 passed。


## 论文格式永久门控

- check_v7_course_format.py：V6 包部件、原封面结构、样式、页面、32 项目录与页码。
- ordinary body run / actual PDF font checks：拒绝正文误继承引用的小字号，要求实际 PDF 宋体 12 pt。
- embedded scientific figure checks：每幅实际嵌入图与源 PNG 字节一致，拒绝旧模板图片替换。
- native table / baseline transcription checks：14 张原生表格与 Markdown 一致，宽表拆分前后原数值不变。
- 本次实际：26 页全页目视通过；两个故障副本按预期被拒绝。此为论文验收，不新增 API 或应用性能结论。


## 2026-12-10 ENV-013: legacy V6 runtime incorrectly accepted for current RL application

Root cause: deploy/local.py checked saved-model versions but omitted the mandatory gymnasium==1.4.0 dependency. A V6 environment returned ready=True while importing the latest application failed with ModuleNotFoundError: gymnasium. The declared runtime requirements already contain the package. Added its exact version to the startup dependency gate. Regression: tests/test_local_runtime_dependencies.py covers missing, incompatible and pinned versions. Before: 2 failed, 1 passed. After and complete regression commands/results are recorded in the separate 2026-12-10 verification report. No model, data split, research outcome or validation threshold changed; no live API requests used.


## 2026-12-10 final verification evidence

Full Python regression: 206 passed + 11 subtests, 0 failures/errors/skips (44.49s); TypeScript passed; production browser 4 passed; final launcher verified 2894 files, 6 production models and 60 research checkpoints. Commands, fixture hashes, the initial four missing-development-pool failures and scope limitations are documented in [2026-12-10 verification](../../GITHUB_READINESS_CHECK_20261210.md). Verified source is local commit dbe08cd, based on f7e38a9. The user authorized publication of the V6 paper replacement and startup fix; Experience Lab integration and server deployment are outside this publication. V7 paper artifacts were removed by user request; older DOC-010/011/012 records above are historical and their retired paper-format tools are not current gates. Current V6 gates: paper/qa/v6_header_fix_20261210/check.json. No live LLM API requests.
