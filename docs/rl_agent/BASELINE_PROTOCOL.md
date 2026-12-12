# 公平基线协议

B01 CNN、B02 RR+Fusion、B03多模型、B04全部工具、B05固定seed随机、B06置信度规则，与RL使用完全相同的可见证据、概率平均和预算。
阈值规则固定0.85，按LR→CNN→RR→Fusion→RF获取，达到阈值接受，否则工具用尽拒识。
B07用策略训练患者拟合一步预期熵下降/成本；B08拟合一步后最优接受/拒识效用减成本。两者均ExtraTrees回归，可观测状态输入，部署没有逐案例隐藏信息。
B08不是全路径最优监督Oracle。完整组合Oracle和B09 LLM对照尚待执行。LLM Provider接口已经实现，缺少真实服务配置的实验不填值。
多种子结果逐个保留，不能按外层成绩挑最好种子作为方法结果。
接受样本Macro-F1使用固定四标签；BalancedAccuracy仅平均实际有support类别的recall。
AURC_accepted只对获得并接受的预测作置信度排序，覆盖轴分母为全体任务，不能替代全任务AURC。
拒识样本缺少预测时概率为null；无接受样本时分类指标、ECE及risk均为null。
