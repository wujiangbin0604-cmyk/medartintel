# MedArtIntel V7 项目审计

审计日期：2026-12-07。基于本地 V6 工作区，分支 `feature/v7-rl-ecg-agent`。
已有未提交论文 QA 文件及 Umi appData，保留，不纳入 V7 源码变更。

| 既有模块 | 可复用成果 | V7 接口 |
|---|---|---|
| README.md、PAPER_V6.md | 历史范围、限制、部署说明 | 保留 V6，追加 V7 索引 |
| data/mitdb | 48 条真实 WFDB 信号与专家定位 | 离线窗口、过去 RR |
| data/processed/mitdb44_nsvf_v1 | 253 点滤波窗口、固定患者划分 | 不打开原 test.npz |
| research_extensions/rhythm_fusion/data/development.npz | 86,286 拍、37 患者组，七维历史 RR 及掩码 | 真实证据缓存输入 |
| src/models/classifiers.py | LR、RF、HeartbeatCNN | CNN 结构不改；LR/RF 独立重拟合 |
| research_extensions/rhythm_fusion/src | 双分支模型、训练侧 scaler、60 个 checkpoint | 固定 fold0/seed20261118 A0/A2 工具 |
| research_extensions/uncertainty | 独立校准与拒识历史结果 | 不移用旧测试阈值作为新验证结论 |
| src/evaluation/final_explanations.py | Integrated Gradients | 保留原解释接口 |
| web/backend/model_registry.py、ecg_service.py | 六模型注册、真实信号推理 | 保留；新增 V7 独立策略注册 |
| web/backend/app.py、production.py | FastAPI、静态 SPA | 增加 agent/rl 路由 |
| web/frontend | React/Umi、Ant Design、ECharts | /agent、/rl-lab、/agent-lab |
| web/backend/heartbeat_hunter.py | Heartbeat Hunter | 不修改游戏逻辑 |
| tests、deploy | Python/Playwright、Linux/Windows 包 | 新增独立测试、版本包 |

## 数据关系与直接复用风险

V6 开发数据包含原 train+val，原 test 的 6 个患者组继续隔离。
201/202 是同一患者组。原 V6 已被反复分析，不能称为盲测。
V6 的五折 OOF 模型拟合患者不同，直接混合再划分 RL 患者会产生间接泄漏。
首轮使用固定第 0 折：20 个基础拟合患者、5 个早停患者和4个旧校准患者，均与8个外层患者隔离。
将这8个患者用预先固定随机排列分成4个策略训练、1个验证、1个校准、2个最终评估患者。
这一协议只支持可行性研究；稀有类支持不足及单一外层基础模型限制必须报告。
正式嵌套多外层、外部迁移、表示因果结论不能由这一轮推导。

## 工具映射

RUN_CNN→A0，RUN_FUSION→A2（必须先获得RR），RUN_LR/RF→相同fit患者重拟合的传统模型。
ANALYZE_RR→rhythm_at 的过去事件特征；质量/形态→真实滤波信号的描述统计。
缓存预计算与实时逐动作执行共享一个工具源；只有执行过的证据进入状态。
分类器固定为已获得概率的等权算术平均，所有策略共享。标签仅用于奖励和独立评估。

## 运行条件

已具备 PyTorch、NumPy、FastAPI、pytest、本地 Node 依赖和原始数据。
缺失 Gymnasium/TensorBoard，在隔离 .venv 中安装。无可用 LLM 密钥；Provider 应配置后使用，不能生成虚假调用记录。
服务器发布包可本地制作，运行验证环境为 Windows 本机，远程部署另行记录。
