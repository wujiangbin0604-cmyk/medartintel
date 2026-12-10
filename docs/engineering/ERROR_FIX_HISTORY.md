# Agent V3 错误修复记录

日期：2026-12-08。版本：agent-v3（工作区未提交）。基线SHA：67f61f17d8d1160f90fd168fe4c5e07598c951bd。

## 实际修复

- Task/Action/Report/Evidence/ToolResult/Session 分为六类严格契约；五个调用阶段绑定自己的Schema和Prompt。
- 旧assistant输出不再作为后续阶段示例。多轮只读取相同heartbeat的有效决策状态。
- Provider按结束原因、完整JSON、语法、Pydantic、数值来源逐层校验。阶段输出预算不同。
- 重试上限三次：正常生成、原Schema+实际校验错误重生成、紧凑上下文重生成；每次均重新申请预算。
- 请求账本使用进程间文件锁，统一记录授权/已用/剩余请求、token、用量、耗时、重试与未知费用。未知金额不记为零。
- Fact ID绑定task/evidence/field，核验单位、类别索引与数值；百分比由后端格式模块渲染。
- 已完成分类、工具、轨迹与报告状态独立。报告失败保留真实已执行结果。
- 非LLM方法输出确定性同契约报告；八类任务共享明确的验收条件和分母。
- 原始失败、修复前复现、九类本地恢复回放、新API六次合成验证、实际工具本地集成分别保存。

## 修复前后证据

- 旧真实基准：31/40 完成，9/40失败，保留原文件不更名、不覆盖。
- 最小复现：修复前3失败，接入V3后3通过。
- 九类错误恢复：9/9本地重建输入恢复通过，首次0/9、重试9/9；真实API用量0。由于历史缺原始响应，不称为原始响应回放。
- 新API：最多6次生成的授权测试已完成6次；合成输入6/6成功、无需重试。结论只用于接口结构化兼容性。
- 完整关联回归、页面验证及40任务本地集成结果以 V3_ACCEPTANCE.json 为准。

## 可复现位置

- tests/agent/test_llm_reproduction.py
- tests/agent/test_llm_contracts.py
- tests/agent/test_hybrid_v3.py
- src/rl_agent/experiments/replay_llm_failures.py
- src/rl_agent/experiments/evaluate_agent_v3.py
- src/rl_agent/experiments/evaluate_api_v3.py

真实API脚本禁止覆盖已完成结果，且其硬请求预算已耗尽；重复执行必须使用新实验ID和新的授权。原始数值声明的来源/单位可验证；自由文本的临床语义没有人工裁定。


## 双API真实重跑与V3.1修复

首轮48项完整ECG任务：47项满足，1项DeepSeek LLM RR失败；保留原失败和全部掩码/响应。
修复后独立9项动作相关回归均满足。Python 80 passed，浏览器4 passed。
实际API用量：合成48次；完整ECG与修复共271次（含重试，硬上限360）。
修改文件：contracts.py、provider_v3.py、web/backend/rl_agent.py、compare_api_v3.py、3个回归测试/页面配置及生成的阶段Prompt。
指标独立复算通过；旧LLM基准及主科研输入hash保持不变。完整证据：API_RERUN_20261208_REPORT.md。


## 2026-12-08 DOC-010 / DOC-011 / DOC-012

按用户明确选择恢复 V6 课程论文原封面、目录、字体、表格与页码格式。新增 build_v7_course_format.py 和 check_v7_course_format.py，保留 56 个模板包部件，并将普通正文引用格式与图片内容匹配作为永久门控。实际完成 26 页逐页检查、32 项目录核对、14 张表的原值检查、5 幅图的源文件比对和两项故障注入拒绝检查。旧 15 页版式记录保留为历史；本次无新增 API 请求。完整记录：paper/review/v7_v6_format_20261208.md。


## 2026-12-10 ENV-013: legacy V6 runtime incorrectly accepted for current RL application

Root cause: deploy/local.py checked saved-model versions but omitted the mandatory gymnasium==1.4.0 dependency. A V6 environment returned ready=True while importing the latest application failed with ModuleNotFoundError: gymnasium. The declared runtime requirements already contain the package. Added its exact version to the startup dependency gate. Regression: tests/test_local_runtime_dependencies.py covers missing, incompatible and pinned versions. Before: 2 failed, 1 passed. After and complete regression commands/results are recorded in the separate 2026-12-10 verification report. No model, data split, research outcome or validation threshold changed; no live API requests used.


## 2026-12-10 final verification evidence

Full Python regression: 206 passed + 11 subtests, 0 failures/errors/skips (44.49s); TypeScript passed; production browser 4 passed; final launcher verified 2894 files, 6 production models and 60 research checkpoints. Commands, fixture hashes, the initial four missing-development-pool failures and scope limitations are documented in [2026-12-10 verification](../../GITHUB_READINESS_CHECK_20261210.md). Verified source is local commit dbe08cd, based on f7e38a9. The user authorized publication of the V6 paper replacement and startup fix; Experience Lab integration and server deployment are outside this publication. V7 paper artifacts were removed by user request; older DOC-010/011/012 records above are historical and their retired paper-format tools are not current gates. Current V6 gates: paper/qa/v6_header_fix_20261210/check.json. No live LLM API requests.
