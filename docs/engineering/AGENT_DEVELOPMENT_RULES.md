# MedArtIntel — Agent 开发与科研实验强制执行规则

本规则适用于 MedArtIntel 项目全部 Agent、LLM、强化学习、后端接口、科研实验及前端开发任务。

## Rule 01：错误必须进行根因修复

每次发现错误，按照以下流程执行：

1. 保存完整错误日志；
2. 定位实际报错模块；
3. 提取最小可复现案例；
4. 分析输入、输出及状态变化；
5. 确定根本原因；
6. 修复对应代码；
7. 添加针对性回归测试；
8. 重新执行相关任务；
9. 执行关联模块回归测试；
10. 更新错误修复记录。

以实际问题修复和测试通过作为任务完成标准。

保持原有校验强度、科研协议、任务要求和评价标准。

## Rule 02：Schema 是结构化通信的唯一契约

所有 LLM 结构化输入输出以实际 Pydantic Schema 为准。

分别建立独立的：

- TaskSchema；
- ActionSchema；
- ReportSchema；
- EvidenceSchema；
- ToolResultSchema；
- SessionSchema。

每种 Schema 对应独立的 Prompt、消息构建器、输出解析器与校验器。

从代码中的实际 Schema 自动生成 JSON Schema，并将其提供给对应的 LLM 调用阶段。

保持 Schema 的 required、字段类型、枚举值和 extra="forbid" 配置。

针对以下历史错误建立永久回归测试：

- ReportSchema 缺失 claims；
- TaskSchema 缺失 task_summary；
- TaskSchema 缺失 intent；
- LLM 返回错误阶段的 Schema；
- LLM 返回 Schema 之外的字段；
- TaskSchema 与 ReportSchema 混用。

每次修改 Schema 后，同步更新 Prompt、API、前端类型定义及测试。

## Rule 03：LLM 调用阶段严格隔离

将 Agent 的 LLM 调用明确划分为：

```text
TASK_PARSING
ACTION_SELECTION
EVIDENCE_SUMMARIZATION
REPORT_GENERATION
MULTI_TURN_UPDATE
```

每个阶段拥有明确的输入输出契约。

分别管理：

- System Prompt；
- 当前任务；
- 允许访问的上下文；
- 目标 Schema；
- 最大输出长度；
- 响应校验；
- 请求日志。

Task Parsing 阶段输出结构化任务。

Action Selection 阶段输出合法动作。

Report Generation 阶段输出符合 ReportSchema 的分析报告。

多轮对话只继承必要的任务状态和有效证据，每次调用根据当前阶段重新构建消息。

## Rule 04：JSON 完整性校验

所有 LLM 结构化响应必须经过：

```text
Provider Response
    ↓
Finish Reason Check
    ↓
JSON Completeness Check
    ↓
JSON Parsing
    ↓
Pydantic Validation
    ↓
Semantic Validation
    ↓
Result
```

重点检查：

- finish_reason；
- 输出 Token 数；
- JSON 字符串完整性；
- 括号闭合；
- 分隔符；
- 转义字符；
- 流式响应拼接；
- Schema 字段；
- 字段语义。

优先使用 Provider 实际支持的 JSON Schema Structured Output。

对于仅支持 JSON Object 模式的 Provider，继续执行完整的本地 Schema 校验。

流式响应在完整接收后执行最终 JSON 解析。

根据实际输出规模配置合理的 Token 预算。

针对历史错误建立测试：

```text
JSONDecodeError:
Unterminated string

JSONDecodeError:
Expecting ',' delimiter
```

完整记录原始响应、finish_reason、输出长度和错误位置，以证据确定截断或格式错误的原因。

## Rule 05：LLM 输出重试与错误恢复

建立统一的结构化输出恢复流程。

第一次响应：

正常结构化生成。

第二次响应：

根据实际校验错误，要求模型按照原始 Schema 重新生成完整结果。

第三次响应：

使用精简上下文、必要证据与更紧凑的输出格式重新生成。

每次重试前检查：

- 剩余 API 请求预算；
- 剩余 Token 预算；
- 剩余费用预算；
- 剩余执行时间；
- 用户授权范围。

重试次数采用可配置上限。

达到执行预算后，保存真实失败状态和已取得的有效结果。

将首次成功率、重试成功率、最终成功率分别统计。

保持模型原始失败记录，确保重试过程可审计。

## Rule 06：所有报告必须引用真实数值证据

针对历史错误：

```text
ValueError: Report must cite an actual numeric fact
```

建立统一的 Evidence Fact Registry。

每次工具执行后，将实际返回结果转换为具有唯一标识的结构化证据。

例如：

```json
{
  "fact_id": "FACT_001",
  "evidence_id": "EVIDENCE_001",
  "source_tool": "RUN_LR",
  "field": "probabilities.N",
  "value": 0.5032652020454407,
  "unit": "probability"
}
```

报告生成阶段读取已获取证据的 Fact Registry。

所有数值声明关联对应的 fact_id。

优先由后端根据 fact_id 渲染最终数值，LLM 负责证据选择和语义组织。

允许引用的证据包括：

- 分类概率；
- 模型预测分数；
- RR 间期；
- 预测熵；
- 模型分歧；
- 形态特征；
- 信号质量指标；
- 工具调用次数；
- 累计成本；
- 剩余预算；
- 实际工具执行耗时；
- 强化学习动作价值。

每项声明同时校验：

1. Evidence ID 存在；
2. Fact ID 存在；
3. 证据来源属于当前任务；
4. 对应工具已经成功执行；
5. 数值与原始证据一致；
6. 单位一致；
7. 类别索引一致；
8. 数值转换符合预设格式；
9. 证据能够支持对应陈述。

百分比转换、有效数字及浮点数容差由统一数值格式化模块处理。

使用实际 ReportSchema 实现字段映射，保持现有报告接口兼容。

## Rule 07：强化学习 Agent 职责边界

统一 Agent 系统职责：

```text
LLM
负责理解任务与组织报告

RL Policy
负责动作选择与序贯决策

ECG Tools
负责真实信号分析与模型推理

Evidence Store
负责证据存储与追溯

Decision Controller
负责预算、合法动作和终止决策

Validator
负责结构与语义校验
```

强化学习策略输出合法动作及实际动作价值。

ECG 工具输出真实专业数值。

LLM 根据有效证据生成报告。

保持模型预测、分类结果、拒识结果、工具轨迹及累计成本的一致性。

报告生成失败时保留已经完成的强化学习决策、工具执行和证据记录，并独立记录报告阶段状态。

## Rule 08：任务完成必须满足实际任务要求

统一建立以下任务状态：

```text
workflow_completed
task_requirement_met
tools_completed
classification_completed
report_completed
schema_valid
evidence_valid
numeric_consistent
```

分别评价各阶段完成情况。

针对当前八类任务建立独立的验收标准：

### single_beat

完成目标心拍分析、分类或拒识决策，以及任务要求的有效报告。

### compare

完成用户要求的模型调用及模型对比。

### rr

完成 RR 工具调用，并引用对应节律证据。

### conflict

完成要求的多模型推理及模型分歧分析。

### multi_turn

正确继承上一轮任务状态、目标心拍及相关证据，完成当前新增要求。

### report

生成符合 ReportSchema 且通过证据验证的报告。

### budget

在指定分析预算内完成合法的分析与终止决策。

### trace

生成完整、可回放、可追溯的工具调用轨迹。

对于 Rule、DQN 和 QR-DQN 等非 LLM 策略，使用统一的确定性报告生成器支持结构化报告和证据追溯。

根据任务本身的能力要求，分别统计原生策略能力与完整系统能力。

## Rule 09：所有 Agent 使用公平的任务评价协议

统一 Rule、LLM、DQN、QR-DQN、Hybrid 的：

- 数据范围；
- 心拍选择；
- 标签空间；
- 工具集合；
- 工具成本；
- 分析预算；
- 任务要求；
- 评价指标。

分别记录：

```text
Workflow Completion Rate
Task Requirement Success Rate
Schema Validation Rate
JSON Parsing Success Rate
Evidence Reference Accuracy
Numeric Consistency
Tool Success Rate
Classification Coverage
Selective Risk
Average Tool Calls
Average Cost
Average Latency
```

记录每项指标的实际分母及计算范围。

工作流完成、任务要求满足和分类正确作为三个独立评价维度。

失败任务保留在完整评价记录中。

报告失败与分类决策成功可以同时存在，按照预先定义的指标分别统计。

## Rule 10：Hybrid Agent 专项验收

Hybrid Agent 必须完成以下完整链路：

```text
LLM Task Parsing
    ↓
Structured Task
    ↓
RL Policy Execution
    ↓
ECG Tool Execution
    ↓
Evidence Registry
    ↓
LLM Report Generation
    ↓
Schema Validation
    ↓
Evidence Validation
    ↓
Final Result
```

每个阶段保存独立执行状态及耗时。

重点检查：

- LLM 任务解析是否使用 TaskSchema；
- RL 是否获得正确的任务目标；
- 动作掩码是否正确；
- 预算是否正确传递；
- 证据是否正确传递；
- 报告是否使用 ReportSchema；
- 数值引用是否准确；
- 多轮上下文是否正确；
- JSON 输出是否完整。

针对不同阶段建立独立单元测试和集成测试。

## Rule 11：API 请求与费用预算

建立全局 API Budget Manager。

每次 LLM 请求和重试均通过统一预算管理器。

记录：

- 用户授权请求数；
- 已使用请求数；
- 剩余请求数；
- Prompt Tokens；
- Completion Tokens；
- Provider；
- Model；
- 请求耗时；
- 费用估算；
- 重试次数。

所有模块共享同一预算状态。

优先使用本地测试、历史响应回放和模拟 Provider 完成工程修复验证。

真实 API 调用在用户已授权范围内执行。

区分模拟测试、历史响应回放和真实 API 实测结果。

预算耗尽时保存完整实验状态及待执行任务。

## Rule 12：科研结果与历史实验保护

所有修复建立独立实验版本。

保存原始失败日志、修复后结果及对照记录。

保持历史实验的：

- 数据划分；
- 患者隔离；
- 标签定义；
- 模型权重；
- 评价标准；
- 随机种子；
- 实验配置；
- 原始预测结果。

工程修复与科研方法修改分别记录。

重新运行实验时生成新的实验 ID 和结果目录。

使用真实运行结果更新研究结论。

## Rule 13：错误必须转化为永久回归测试

针对每一种已经发生的错误建立 Regression Test。

至少包含：

```text
test_report_requires_numeric_fact

test_report_claims_required

test_task_summary_required

test_task_intent_required

test_schema_rejects_extra_fields

test_task_report_schema_isolation

test_truncated_json_response

test_unterminated_json_string

test_missing_json_delimiter

test_finish_reason_handling

test_streamed_response_integrity

test_numeric_fact_reference

test_numeric_percentage_conversion

test_evidence_provenance

test_multi_turn_context

test_hybrid_end_to_end

test_request_budget_enforcement

test_failed_task_accounting

test_task_requirement_validation
```

每次修复后运行对应测试，并执行全部相关回归测试。

已修复的问题持续纳入后续开发验收范围。

## Rule 14：错误知识库

建立：

```text
docs/engineering/ERROR_KNOWLEDGE_BASE.md

docs/engineering/REGRESSION_TEST_MATRIX.md

docs/engineering/ERROR_FIX_HISTORY.md
```

每次错误记录：

```text
Error ID
Error Type
Affected Module
Reproduction Steps
Actual Cause
Affected Tasks
Fix Method
Regression Test
Verification Result
API Budget Used
Commit SHA
```

在开始新任务前读取历史错误知识库。

发现重复错误时检查已有修复为何失效，并完善回归覆盖。

通过持续积累错误知识，提升整个项目的开发质量。

## Rule 15：任务完成门控

每次开发任务结束前执行：

```text
代码修改完成
    ↓
单元测试通过
    ↓
历史错误回归测试通过
    ↓
集成测试通过
    ↓
真实运行验证
    ↓
科研指标复算
    ↓
前端功能验证
    ↓
最终交付记录
```

最终交付必须包含：

- 本次实际修复内容；
- 错误根本原因；
- 修改文件；
- 新增测试；
- 实际测试结果；
- 修复前后指标；
- 实验状态；
- 剩余任务；
- 可复现命令。

以真实运行结果和可复现证据确定任务完成状态。

持续维护本规则，并将新发现的错误及对应回归测试纳入项目长期开发规范。