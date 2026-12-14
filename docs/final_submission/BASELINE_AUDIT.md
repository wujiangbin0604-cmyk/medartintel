# 整改前基线

E盘HEAD为871f1eee0225538648732bbd18ead2d68ce6c2cf，分支feature/v7-rl-ecg-agent，存在未提交修改和V7、Experience研究文件。远程origin为https://github.com/wujiangbin0604-cmyk/medartintel.git。

本轮从GitHub main be08f9fe03495ef65cca3e7d595f51b9385c19c7建立独立release/ecg-ai-final-submission，F盘合并版为相同提交，D盘公开核验快照为504231d。Git无现存Tag，Release页无发布记录。远程主分支包含12月13日已发布的稳定交互与Agent整合，本次未合并experiment/ecg-research-agent-v2。

Python3.12.10、Node24.14.0，当前环境PyTorch2.14.1、Gymnasium1.4.0，前后端依赖和锁摘要见BASELINE_AUDIT.json。最初E盘仅余约5MB，故在C盘独立克隆，F盘保存统一交付。科研冻结清单25061项，141个论文数值来源全部哈希匹配。本轮前置历史测试仅列入基线，未计作本次通过。

整改前明确问题包括V6政策与V7入口冲突、历史V4清单、缺development.npz、未批准代码许可、会话越权、生产页面缺论文入口及依赖/构建清单可复现问题。
