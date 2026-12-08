# MedArtIntel V7 Round2 当前实验与实现清单

实验快照：2026-12-07；文档交付：2026-12-08。项目根目录为 D:\MedArtIntel_V7。

## 数据与协议

- MIT-BIH 开发池：37 个患者组、86,286 个有效心拍；N=77,290、S=2,751、V=5,816、F=429。
- F 类来自 14 个开发患者组；NSVF 外层支持度为 366/18/18/12/15。
- NSV 与 NSVF 分别拟合模型；五折外层、三折内层患者组交叉拟合，split seed=20261207。
- 状态 82 维，动作 9 个；奖励正确 +1、错误 −2、拒识 −0.3、工具成本 λ=1。

## 任务与结果

- 注册队列 747 项：746 Completed、1 Failed；唯一失败为真实 LLM 固定任务套件的汇总任务，其 40 个子任务中 31 完成、9 失败。
- 正式评价 310 行均通过独立工件核验；统计复核 60 组患者配对比较和 30 个方法组。
- 消融重训 110；开发敏感性 210；多折奖励确认 50；风险训练 70。
- 外部适配 54、外部缓存 14、成本泛化训练 24；另外执行两个协议级鲁棒性和策略知识任务。
- 五种子：42、123、2026、3407、9527。
- LLM 请求记录总数 39，其中本轮 benchmark 新增 37、之前 smoke 2；不再发起调用。

## 结果文件

- 主结果：results/rl_agent/formal_summary/method_outer_seed.csv
- 患者统计：results/rl_agent/formal_summary/patient_statistics.json
- 独立核验：results/rl_agent/formal_summary/independent_verification.json
- 独立统计核验：results/rl_agent/formal_summary/independent_statistics_verification.json
- 行级研究总表：results/rl_agent/final_research_summary.csv
- 策略知识总表：results/rl_agent/strategy_knowledge_summary.csv
- 完成矩阵：results/rl_agent/experiment_completion_matrix.csv
- Round2 figure manifest：results/rl_agent/figure_manifest_v2.csv

## 系统

/agent、/rl-lab、/agent-lab 及后端 Agent API、SSE 和证据追溯已集成。自动化页面证据见 results/rl_agent/validation/browser.json。页面验收不等同于临床验证。
