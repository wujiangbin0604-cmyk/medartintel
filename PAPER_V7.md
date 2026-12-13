# MedArtIntel 综合科研论文 V7

当前提交文件：[格式终稿Word](paper/final/ECG_AI_综合科研版V7_格式终稿.docx) · [格式终稿PDF](paper/final/ECG_AI_综合科研版V7_格式终稿.pdf) · [格式源稿](paper/draft/ECG_AI_综合科研版V7_格式终稿.md)。2026年12月13日按福州大学规范完成57项格式核验，86页、10个编号章及独立“结论与展望”，原始实验结果保留。详见[独立核验表](paper/v7_format_final/ECG_AI_综合科研版V7_格式核验表.md)、[实际DOCX属性](paper/v7_format_final/ACTUAL_DOCX_ATTRIBUTES.json)、[逐页核验](paper/v7_format_final/VISUAL_REVIEW.json)与[24篇文献核验](paper/v7_format_final/REFERENCE_AUDIT.csv)。Holm（1979）期号未能从本轮可访问的正式来源确认，未补造；电子会议版本的页码与出版地限制在核验表中说明。

以下为保留的原综合科研稿与研究证据。

《心电智能分析中的节律融合与自主决策研究——基于强化学习与大语言模型的科研Agent》

[Word](paper/final/ECG_AI_综合科研版V7.docx) · [PDF](paper/final/ECG_AI_综合科研版V7.pdf) · [完整正文](paper/draft/ECG_AI_综合科研版V7.md)

V7按V6学校模板整合跨患者分类、节律融合、选择性分类、预算决策、LLM协同和策略知识研究。全文86页，包含11章、中英文摘要、附录、24幅图、26张原生表格、10个原生公式及24项参考文献。V1–V6及V6课程提交文件保持冻结；V7的研究版本规则见[独立版本说明](paper/v7/VERSION_POLICY.json)。

融合模型三个种子各自合并五折OOF后的Macro-F1均值±种子标准差为0.4628±0.0230；患者效用比较中DQN相对Greedy差值+0.4491，95% CI 0.2466–0.6439，Holm p=0.0074，相对Fusion差异未达显著。策略知识门槛为0/5种子及0/5外层；逐种子提取20/20完成，10条候选0条激活，有效复用尚未得到验证。各项结果的患者、心拍、种子与任务分母在正文分别说明。

- [研究结构](paper/v7/RESEARCH_STRUCTURE.md)与[贡献及边界](paper/v7/CONTRIBUTIONS.md)
- [数值证据映射](paper/v7/EVIDENCE_MAP.json)与[逐项审计](paper/v7/NUMERICAL_AUDIT.csv)
- [图表目录](paper/v7/FIGURE_CATALOG.csv)与[文献核验](paper/v7/REFERENCE_VERIFICATION.csv)
- [复现说明](paper/v7/REPRODUCIBILITY.md)、[文件与版面核验](paper/v7/VALIDATION.json)、[修订总结及内部评分](paper/v7/REVISION_SUMMARY.md)
- [作者团队科学审读](paper/v7/REVIEW_SCIENCE.md)与[原问题处理复核](paper/v7/REVIEW_RESOLUTION.md)

原始实验结果按原目录和内容哈希追溯。V7仅整合既有研究，没有新增正式训练或收费LLM实验。软件运行验证沿用正文注明日期的原记录；本次新执行的是论文构建、冻结预测与统计复算、文件一致性及逐页版面检查。完整原研究区含部分未进入紧凑公开仓库的表示、干预及逐请求工件，复现时需按[说明](paper/v7/REPRODUCIBILITY.md)准备相应来源。
