# V7 架构

React/Umi → FastAPI任务服务 → 冻结策略 → 共享动作/预算掩码 → 专业工具 → Evidence Memory → 下一决策。
分类决策固定为已获得模型概率的等权均值，类别顺序N/S/V/F；所有固定策略、规则及RL共享。
LLM Provider可选，使用OpenAI兼容/v1/chat/completions或Ollama端点。HYBRID模式解析任务、由冻结RL选择工具、最后基于证据生成摘要。
RULE/RL模式不需要LLM。未配置Provider时明确失败，不能冒充LLM调用。

src/rl_agent/envs：纯MDP、可观测状态、动作和奖励。
data：真实工具适配、NPZ缓存、哈希与患者协议。
policies/training：DQN系列、基线、Replay、验证选择和完整恢复。
analysis：共同可达状态、患者独立探针、对照干预、真实信号扰动。
deployment：受约束策略注册和LLM Provider。
web/backend/rl_agent.py：有界后台任务与SSE。

服务不把专家标签传给策略、实时事件或报告。标签只在训练奖励和研究评估独立读取。
任务历史持久化JSON；会话和训练控制是单进程内存状态，重启不自动恢复控制会话。CLI可完整恢复checkpoint。
生产使用一个Uvicorn worker；多worker/多机应改为独立任务队列与数据库。
