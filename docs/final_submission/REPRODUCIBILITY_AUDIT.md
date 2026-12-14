# 科研复现审计

PASS — 在Python3.12独立环境，从本次克隆的原始数据与冻结划分实际重建development.npz。命令为 python -m research_extensions.rebuild_development。

脚本核验划分种子20261027与标注摘要，仅读取audit所列开发记录，生成临时train/val，再调用原RR特征构建函数。输出 research_extensions/rhythm_fusion/data/development.npz 为104581198字节，SHA-256为84c34c5e843f9d120eb54a4c9632c7da9f84b1af016104fbfc73920beb5367e8，与历史逐字节一致。原测试数组未打开，模型未训练。

waveform float32为[86286,1,253]，label int64为[86286]，rhythm_features及rhythm_valid_mask float32为[86286,7]，其余数组包括split、sample_id、record_id、annotation_sample、original_label、subject_group。类别支持77290/2751/5816/429，37患者组，201/202合并，100/200保留训练。

普通运行需要原始48条ECG、6个模型、前后端依赖及游戏资产。研究冻结推理增加60个模型、校准及evidence.npz。完整科研测试增加上述开发池和原始预测。正式训练还需完整train/val、配置及算力，本轮未执行。

V7的141个数值来源在本机均找到并匹配冻结摘要。部分表示分析、干预、逐请求记录位于D盘完整研究区，未全部进入公开仓库。docs/final_submission/RESEARCH_SOURCE_LOCATORS.json提供摘要和相对位置。作者需提供缺失冻结来源，或按原方法准备合法数据。敏感请求正文和密钥不入分发，离线验收不等于重新调用LLM重现实验。

实际复算见PAPER_EVIDENCE_AUDIT.md、research_checks.json与rhythm_per_class.csv。本轮测试结果见FINAL_ACCEPTANCE_REPORT.md。
