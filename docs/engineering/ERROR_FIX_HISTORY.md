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

2026年12月10日的环境、失败、复验与发布范围统一见 [验证记录](../../GITHUB_READINESS_CHECK_20261210.md)。

## 2026-12-13 · MERGE-014 · Agent 与交互工作台合并

- 基线为 `504231d46d615b02bf50f90de52376a5c16e77fb`，工程修复为 `e41dea831ba904a6d15f4dd66377092f860db9f1`。修改界面、研究数据读取、发现请求预算及部署打包，保留模型、患者划分、评价锁和阈值。
- 两份工作区的前后端路由不同。旧版缺少动态首页和经验实验室，交互版缺少 V7 Agent。经验页面还依赖本机实验路径。合并路由后，从项目目录读取已发布结果，单独保存新任务状态。五份轨迹解压后逐一核验 SHA-256。标准实验含 30,720 条轨迹、10 条候选经验、0 条通过验证的经验。补充对照只在原始评价锁摘要匹配时加载。未改变历史结论。
- 构建后旧清单还引用 `113.async.js`。初次 Python 回归有 5 项失败、3 项初始化错误，涉及旧清单和缺少的科研开发池。按 [历史摘要](../../reports/runtime_check_20261210/research-fixtures.json) 核对本地 `research_extensions/rhythm_fusion/data/development.npz`，仅用于科研回归。运行与安装均无需该开发池。为推理输入增加精确路径限制与已有文件防覆盖检查。更新清单后回归通过。
- 首次浏览器验证 12 项通过、1 项因旧版标题断言失败。按当前页面标题定位后，增加四条策略名称、实际成本、耗时和同步回放断言。复验 13 项通过，覆盖 390 像素窄屏、模型分歧、交互心脏、Agent 工具报告与双轨回放。
- 使用本地模型和离线模拟验证外部发现失败后的重试预算。实际外部大模型请求 0 次。未重新训练正式模型，未执行云端部署。验证命令与结果见[回归矩阵](REGRESSION_TEST_MATRIX.md#merge-014)。

## 2026-12-14 · UI-015 · 交互首页恢复小游戏邀请

在基线 `678257dc9f93d3661703471340cc8e49d08deb62` 上，首次打开 `/` 时，移动端测试等待 12 秒后仍找不到邀请弹窗。旧引导只挂在 `MedicalLayout`，新首页通过独立布局直接渲染，原组件内的首页判断没有机会运行。

修复提交 `bb5a710ae4ed6a216ab9ec310b3a34eda39f6d17` 将邀请挂在公共布局，仅在 `/` 和 `/dashboard` 启用。两处沿用同一份完成状态。顶栏手柄入口支持重新打开。直接访问 Agent 和游戏页不会触发引导。试玩先进入准备页，用户主动开始挑战时才启动计时。

首次复现为 1 项失败。修复后该用例与其余浏览器用例共 28 项通过，外部大模型请求 0 次。没有改动正式模型、实验参数或结果。详见[回归矩阵](REGRESSION_TEST_MATRIX.md#ui-015)。
