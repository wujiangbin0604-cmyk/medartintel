# 部署

迁移后的开发副本为 D:\MedArtIntel_V7；E盘原件保留，临时训练产物最终复制到results/rl_agent。
分支 feature/v7-rl-ecg-agent。完整zip包含V6静态资源和原始数据，Update zip要求已有V6目录。

```powershell
cd D:\MedArtIntel_V7
.\.venv\Scripts\python.exe -m pip install -r requirements-rl.txt
.\.venv\Scripts\python.exe -m uvicorn web.backend.production:app --host 127.0.0.1 --port 8000
```

Linux：python3.12 -m venv .venv，.venv/bin/python -m pip install -r requirements-rl.txt，然后同一uvicorn模块。
使用已构建dist无需Node。重建前端：cd web/frontend；npm ci；npm run typecheck；npm run build。
研究机可设置ECG_RL_ENABLE_TRAINING=1。公网服务应通过现有访问控制隔离训练入口，不在网页暴露LLM密钥。
Provider变量：ECG_LLM_BASE_URL（包含/v1）、ECG_LLM_MODEL、ECG_LLM_API_KEY。Ollama可用http://127.0.0.1:11434/v1。
ECG_RL_ARTIFACTS可更换实验根目录。任务/训练的单进程管理要求一个worker；Nginx对SSE关闭buffering。
本轮验收为Windows本机，未声称Linux容器、外部LLM或远程服务器实际部署成功。
