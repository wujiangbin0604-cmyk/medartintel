# 跨种子一致性

状态：Completed，实际结果行数 40。机器可复算结果：results/rl_agent/analysis/policy-consistency.json。

共同可达状态使用无标签随机合法采集生成。动作一致率、top3重合、softmax温度1的JSD、Q排序相关逐种子配对。未执行的transition距离和路径分布相似度不补值。
