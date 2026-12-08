# MedArtIntel V7 服务器更新指南

## 范围与准备

发布包是 V7 RL-ECG Agent 研究原型源码和结果快照。服务器更新前备份当前版本、配置、模型、结果和数据库；本包不包含 .env、私钥、虚拟环境、node_modules 或 SQLite 会话数据库。不得把私密 API key 复制进仓库或 ZIP。

校验 releases/v7_round2 下 ZIP 的 SHA256 文件与包内 V7_DELIVERY_MANIFEST.json。Full 包包含项目数据目录；Server_Update 依赖现有兼容 V6 主包。两包保留所有行级汇总表、统计与验收 JSON/CSV、最佳权重和代码；为控制体积，不分发可重建的逐样本 NPZ/GZIP 结果缓存以及 resume/last/step 中间 checkpoint。需要时按 EXPERIMENT_REPRODUCTION_GUIDE.md 从项目数据重新生成。先在隔离环境安装。Round2 证明的是 CPU 研究负载可运行，不提供并发容量或 SLA 结果。

## Windows 更新流程

1. 解压到独立版本目录，基于兼容的 V6 主版本应用 Server_Update 包，不覆盖旧目录。
2. 在项目根创建 venv，激活后执行 python -m pip install -r requirements.txt。
3. 前端目录 web/frontend 执行 npm ci、npm run build。
4. 只从服务器本地私密配置创建 .env；没有业务需求时保持 LLM Provider 关闭。
5. 启动后端：.venv\Scripts\python.exe -m uvicorn web.backend.production:app --host 127.0.0.1 --port 8157。
6. 配置 HTTPS 反向代理、访问控制、脱敏日志与最小权限服务账户。
7. 检查 /dashboard、/agent、/rl-lab、/agent-lab、/rhythm-lab、/ai-inference、/experiments 和 Heartbeat Hunter，再切换流量。

## Linux 主机与回滚

使用独立 venv、锁定依赖、隔离服务账户和 HTTPS 代理；部署前审阅 Linux 脚本及路径设置。保留旧版本和数据库快照，升级失败时恢复前一版本目录和代理路由。不要直接覆盖用户数据库。

## 验收边界

自动化测试证明测试覆盖到的功能可运行，不证明医疗器械合规、临床有效性、容量规划或多中心泛化。临床使用前需独立伦理、隐私、安全、医生对照、前瞻性与法规评估。
