# 训练与恢复

Python3.12，从仓库根目录：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-rl.txt
.\.venv\Scripts\python.exe -m src.rl_agent.data.cache_builder
.\.venv\Scripts\python.exe -m src.rl_agent.training.train --steps 2000
.\.venv\Scripts\python.exe -m src.rl_agent.training.run_suite --steps 25000
.\.venv\Scripts\python.exe -m src.rl_agent.training.train --algorithm double_dqn --steps 25000 --seed 42 --resume
.\.venv\Scripts\python.exe -m src.rl_agent.training.add_baselines
.\.venv\Scripts\python.exe -m src.rl_agent.analysis.policy_analysis
.\.venv\Scripts\python.exe -m src.rl_agent.analysis.transfer
```

新运行目录避免覆盖。resume校验协议完全一致，恢复online/target/optimizer、Replay、采样位置、NumPy/Torch/环境RNG和未结束episode动作。
最终模型保存best.pt（验证平均任务效用最大）、last.pt、resume.pt、阶段checkpoint、history.json、protocol.json、result.json及可用时的TensorBoard。
种子42/123/2026/3407/9527。DQN/Double/Dueling Double/QR共享256×256网络、Adam3e-4、buffer100000、batch128、warmup2000、train_freq4、target1000、epsilon1→.05占30%预算。
QR默认50分位，支持100/200；风险选择支持mean、quantile与精确分数加权离散CVaR。
正式研究不能仅增加步数，应先解决DATA_PROTOCOL中的任务支持和患者数限制。
