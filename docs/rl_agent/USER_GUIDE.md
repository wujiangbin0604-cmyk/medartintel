# ECG Agent 使用指南

在 `/agent` 选择研究协议、外层折、心拍、策略和工具预算，输入可评价的研究任务。Rule/RL 模式使用确定性证据报告；LLM 模式由模型选择工具；Hybrid 模式由 LLM 解析任务、冻结 RL 策略选择动作，再由 LLM 组织报告。工作流、任务要求、分类与报告状态分别展示。

## 模型服务

复制根目录 [.env.example](../../.env.example)为本机 `.env`，配置下表。GPT 使用所选服务提供的 OpenAI-compatible 地址和模型 ID；DeepSeek 地址可设为 `https://api.deepseek.com/v1`；Ollama 等兼容服务按其部署配置。模型 ID 以服务接口返回为准。

|配置|用途|
|---|---|
|ECG_LLM_BASE_URL|OpenAI-compatible API 地址|
|ECG_LLM_MODEL|服务提供的模型 ID|
|ECG_LLM_API_KEY|本机 API 密钥|
|ECG_LLM_MAX_REQUESTS|共享请求上限，包含重试|
|ECG_LLM_MAX_ATTEMPTS|每阶段最多尝试次数，1–3|
|ECG_LLM_MAX_TOTAL_TOKENS|共享 token 上限|

在 LLM_AGENT 或 HYBRID_AGENT 模式运行前设置请求、token 与费用/时间预算。密钥保存在本机私有配置中。每次请求和重试均先预留共享预算；凭据和额度本身不授予额外请求权限。失败记录和重试记录分别保留。Rule/RL 模式无需模型密钥。

## 结果与证据

分类覆盖率以接受心拍数除以全部心拍数计算；接受 Macro-F1 与选择风险需结合覆盖率、各类支持及拒识分布阅读。单拍模型比较用于分析当前案例，泛化性能见冻结研究结果。

报告只引用当前任务成功工具的事实，数值、单位与来源由 Fact Registry 核对。LLM 报告失败时，已完成工具、分类结果和轨迹继续保存。SSE 回放、同拍策略比较、模型版本与原始 JSON 入口见[前端指南](FRONTEND_GUIDE.md)。

## 相关文档

[科研结果](FINAL_RESEARCH_REPORT.md) · [数据协议](DATA_PROTOCOL.md) · [API](API_DOCUMENTATION.md) · [部署](DEPLOYMENT_GUIDE.md) · [模型接口联调记录](../engineering/GPT_DS_API_BENCHMARK.md)。

平台用于研究与教学，模型输出结合患者分组、校准方式及验证范围解释。医学用途提示见[项目首页](../../README.md#科研文档引用与许可)。
