# 部署指南

本地环境和首次启动统一见 [DEPLOY_LOCAL.md](../../DEPLOY_LOCAL.md)。研究与 Agent 依赖使用根目录 `requirements-rl.txt`，启动后访问 `/agent`。Linux 使用 Python 3.12 虚拟环境及同一 uvicorn 模块。

仓库提供构建后的 `web/frontend/dist`；重建使用 `npm ci`、`npm run typecheck`、`npm run build`。发布包文件以构建器产生的清单逐项核对。

模型地址、模型 ID、密钥及请求预算统一见 [Agent 使用指南](USER_GUIDE.md#模型服务)。`ECG_RL_ARTIFACTS` 可更换实验根目录。研究机以 `ECG_RL_ENABLE_TRAINING=1` 启用训练；公网访问控制需隔离训练入口，密钥只保存在服务端。

任务与训练管理采用单 worker；Nginx 的 SSE 接口关闭 buffering。完整更新步骤见 [SERVER_UPDATE_GUIDE.md](SERVER_UPDATE_GUIDE.md)。验证环境为 Windows 本机；容器及远程部署结果分别记录。
