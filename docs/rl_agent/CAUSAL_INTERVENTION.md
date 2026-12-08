# 定向干预

representation-analysis.json的interventions保存seed42各已完成算法的探针方向及等范数随机方向，强度−1/0/+1。
方向来自训练患者的错误探针logistic系数，并转换回隐藏空间、归一化。通过隐藏层forward hook干预，冻结所有分类器与策略权重。
比较外层300个固定随机心拍的RR/Fusion/ACCEPT/ABSTAIN episode频率、分类、成本及效用。
这是一项描述性方向实验：单探针、单seed、少患者，随机方向仅一个，尚不足以说明稳定概念的因果机制。
方向消融、多方向重复、等激活尺度和多强度剂量尚待执行；没有把任何性能差异写成知识已存在。
