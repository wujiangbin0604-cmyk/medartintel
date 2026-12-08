# API

完整请求/响应模式由运行服务 /docs 和 /openapi.json 提供。

| 路由 | 功能 |
|---|---|
| POST /api/agent/sessions | 建立多任务会话 |
| GET /api/agent/samples | 无标签真实心拍列表 |
| POST /api/agent/tasks | heartbeat_id、policy_id、budget、message、mode、可选session_id，返回202 |
| GET /api/agent/tasks/{id} | 状态、无标签波形、完成结果 |
| GET .../{id}/events | SSE，after游标避免重复 |
| GET .../{id}/trajectory、evidence、report | 可回放步骤、证据、结构报告 |
| POST .../{id}/cancel | 合作式取消，已启动工具完成后生效 |
| GET /api/rl/policies、policies/{id} | 哈希验证的冻结策略 |
| POST /api/rl/training | 有界参数和单并行训练队列 |
| GET /api/rl/training/{id}、.../events | 状态与SSE |
| POST /api/rl/training/{id}/pause、resume、cancel | checkpoint级合作控制 |
| GET /api/rl/experiments、experiments/{id} | 完成/运行的研究产物 |
| GET /api/rl/history、trajectories、transition-matrix | 实际训练和路径数据 |
| GET /api/rl/policy-consistency、representation-analysis、transfer-results | 分析产物；无产物返回Planned |

事件包含event_type、task_id、policy_id、timestamp、step及实际动作/掩码/估值/证据。
tool_started在真实计算前发送，tool_completed含结果和实际elapsed_ms。规则策略Q值为null，不伪造值。
任务最多排队4个、工具worker2个；训练worker1个。训练默认关闭，通过ECG_RL_ENABLE_TRAINING=1在受控研究主机启用。
所有动作选择重复检查合法性。策略路径不从用户输入拼接，必须先在受控注册表匹配；缓存和checkpoint检查哈希。
