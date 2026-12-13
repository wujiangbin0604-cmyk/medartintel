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

2026年12月10日的环境、失败、复验与发布范围统一见 [验证记录](../../GITHUB_READINESS_CHECK_20261210.md)。

## MERGE-014

2026-12-13 在 Windows 和 Python 3.12 下验证 `e41dea831ba904a6d15f4dd66377092f860db9f1`。完整科研测试使用匹配历史摘要的本地开发池。前端依赖已安装，Chrome 可用。

```powershell
Set-Location web/frontend
.\node_modules\.bin\tsc.cmd --noEmit
.\node_modules\.bin\max.cmd build
Set-Location ../..
.\.venv\Scripts\python.exe -B deploy/ubuntu22/build_release.py --manifest-only
$tempTarget = '.test_tmp/run-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -B -m pytest -q --tb=short --basetemp $tempTarget
Set-Location web/frontend
.\node_modules\.bin\playwright.cmd test --config playwright.studio.config.ts
Set-Location ../..
.\start-local.ps1 -CheckOnly
# 另开终端运行 .\start-local.ps1 -Port 8157 后检查真实服务
.\.venv\Scripts\python.exe -B deploy/ubuntu22/verify_bundle.py --api http://127.0.0.1:8157
```

| 验证项目 | 实际结果 |
|---|---|
| 类型、构建、浏览器 | 类型检查、生产构建通过，13/13 项浏览器测试通过 |
| Python | 226 项通过，另有 19 项子测试通过，72 条第三方弃用及观察空间警告 |
| 文件与模型 | 3,410 份文件摘要匹配，48 条记录、62 个关卡、6 个生产模型、60 个科研检查点和 120 个阈值通过检查 |
| 真实接口 | 18/18 项参考预测匹配，单拍科研推理 2 个模型，24 组不确定性结果 |
| 经验与预算 | 5 个种子、30,720 条轨迹，双轨回放使用 253 点心拍，失败重试按共享额度阻断，外部大模型调用 0 次 |
| 增量升级 | 使用 `make_package` 从工程修复版生成 142 个更新文件，在 `504231d` 临时副本上执行 `apply_update.py --check`，3,410 个运行文件全部通过 |

## UI-015

2026-12-14 复核交互首页的「心跳猎人」邀请，修复提交 `bb5a710ae4ed6a216ab9ec310b3a34eda39f6d17`。

| 测试范围 | 检查结果 |
|---|---|
| 首次打开交互首页 | 修复前移动端测试 1 项失败。修复后只显示一个邀请，关闭和返回均不会重复弹出 |
| 进入与跳过 | 跳过不请求游戏服务。试玩先检查关卡，教程不启动计时。支持 Escape 关闭、顶栏重开和减少动效 |
| 真实浏览器 | 28 项通过，包含 15 项引导及游戏相关用例、13 项首页、Agent 与实验室回归。另检查 1366×768、390×844、320×568、844×390 下的弹窗边界和按钮可见性 |
| Python 全量回归 | 226 项通过，另有 19 项子测试通过。75 条警告来自依赖弃用提示和 Gymnasium 观察空间边界检查。使用 MERGE-014 记录的本地开发池 |
| 前端与服务 | TypeScript 和生产构建通过，3,410 个文件校验一致，6 个模型已加载，18/18 项参考预测匹配，外部大模型请求 0 次 |

在项目根目录运行以下命令。首次复现只需在前一版本的已构建服务上运行新增的移动端用例，完整复验使用当前生产构建。最后一条命令需要已启动的本地 8157 服务。

```powershell
Set-Location web/frontend
.\node_modules\.bin\tsc.cmd --noEmit
.\node_modules\.bin\max.cmd build
.\node_modules\.bin\playwright.cmd test --config playwright.studio.config.ts -g "交互首页首次推荐"
.\node_modules\.bin\playwright.cmd test --config playwright.studio.config.ts
Set-Location ../..
.\.venv\Scripts\python.exe -B deploy/ubuntu22/build_release.py --manifest-only
$tempTarget = '.test_tmp/run-' + [guid]::NewGuid().ToString('N')
.\.venv\Scripts\python.exe -B -m pytest -q --tb=short --basetemp $tempTarget
.\.venv\Scripts\python.exe -B deploy/ubuntu22/verify_bundle.py --api http://127.0.0.1:8157
```
