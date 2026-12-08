# 扰动与迁移

状态：Completed，实际结果行数 54。机器可复算结果：results/rl_agent/analysis/transfer-results.json。

冻结策略，对真实窗口执行高斯噪声0.02/0.05/0.1mV、漂移、工频、局部缺失、幅值及RR缺失，并重新计算所有模型/信号工具。仅400拍，不等于连续ECG端到端鲁棒性。INCART外部接入与few-shot尚未执行。
