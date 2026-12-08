# ECGAnalysisEnv-v0

Gymnasium标准reset(seed,options)和step(action)五元返回。CachedECGAnalysisEnv与LiveECGAnalysisEnv共用全部转移代码，区别只在source.execute。
每episode一个心拍。reset后证据全部缺失，环境不提前调用分类器。执行动作才揭示相应结果。
真实确定性工具最多各调用一次。Fusion要求RR已获取，ACCEPT要求有效概率，ABSTAIN始终可用。
工具预算耗尽后保留可接受/拒识动作，不隐式猜测类别。终止后step抛错，必须reset。
预算是MDP的一部分，有限工具状态最多7次工具加1次终止，不使用人为时间截断。
非法动作抛ValueError，不扣预算，也不自动替换动作。动作掩码同时进入探索、贪心选择、Bellman目标和部署。
固定options.index必须在允许患者池中；随机种子重置复现。训练默认患者均衡；独立评估逐拍遍历自然分布。
