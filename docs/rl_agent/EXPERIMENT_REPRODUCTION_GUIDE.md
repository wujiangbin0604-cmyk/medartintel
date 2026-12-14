# 当前复现入口

本轮补充[开发池重建及依赖说明](../../REPRODUCIBILITY_AUDIT.md)。论文版本见[提交清单](../../paper/SUBMISSION_MANIFEST.json)。以下为各轮历史方法。

# 实验复现指南

## 环境与锁定

项目根目录 D:\MedArtIntel_V7；Python 3.12、PyTorch CPU 2.14.1、Gymnasium 1.4、NumPy 2.5。当前无 CUDA，Round2 正式任务使用 CPU。所有正式记录保存代码、缓存、模型和 split 哈希。

NSV/NSVF 分开评价；患者组作为切分单元；五外层、三内层交叉拟合；split seed=20261207。RL 种子为 42、123、2026、3407、9527。主奖励 correct=+1、incorrect=−2、abstain=−0.3、tool cost lambda=1。

## PowerShell 命令

    Set-Location D:\MedArtIntel_V7
    .\.venv\Scripts\Activate.ps1
    python -B -m src.rl_agent.experiments.dispatch_registered_studies --workers 4 --kinds ablation sensitivity risk external cost reward_confirmation robustness knowledge
    python -B -m src.rl_agent.experiments.plot_round2_figures
    python -B -m pytest tests/rl_agent tests/agent -q

注册任务会复用已完成结果。不要在本轮添加 llm 到 kinds；真实 Provider 会消耗 API 用量。主 Nested-CV 结果已保存，文档生成不需要重训。

前端回归：

    Set-Location D:\MedArtIntel_V7\web\frontend
    node .\node_modules\@playwright\test\cli.js test --config playwright.v7.config.ts

测试配置会启动本地后端 127.0.0.1:8157；检查 results/rl_agent/validation/browser.json 与截图。

## 来源核验

逐行结果位于 results/rl_agent/formal_summary/method_outer_seed.csv；患者指标位于 patient_results.csv；独立核验位于 independent_verification.json 和 independent_statistics_verification.json。使用 patient_statistics.json 查看患者配对比较与 Holm 校正。不要把重复种子、方法行或扰动条件当独立患者。

Round2图表源文件含 47 个图的 PNG/SVG/CSV/JSON；机器清单为 results/rl_agent/figure_manifest_v2.csv。
