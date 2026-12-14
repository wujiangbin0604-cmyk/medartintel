# 干净克隆实际测试

从GitHub远程main be08f9fe03495ef65cca3e7d595f51b9385c19c7在独立C盘目录克隆，建立release/ecg-ai-final-submission。为节省网络使用本机相同Git对象缓存，所有工作文件按Git对象SHA检出，缺失历史对象从远程补齐。未使用原工作树未提交源码替代检出，未合并实验Agent V2。

系统Python3.12.10新建独立env，实际pip install -r requirements-rl.txt -c requirements-lock.txt安装，pip check通过，PyTorch2.14.1、Gymnasium1.4.0。前端npm ci按锁文件安装，TypeScript和生产build通过。测试禁用外部API预算，不使用.env或原venv。重建development.npz后运行科研测试。

第一次完整Python为221通过、3失败、3错误、19子测试通过。问题为新前端构建后旧清单过期，以及沙箱长TEMP导致Windows启动器门控按设计拒绝。改用F盘新短临时目录并刷新清单，保持断言。第二次222通过、2失败、3错误，刷新清单的前置步骤曾被第三方runtime许可目录误判中断，已修复精确目录门控并新增回归。最终统计以FINAL_ACCEPTANCE_REPORT为准，全部失败日志保留。

第一次浏览器28通过1失败，CPU线程争用令策略Q值在断言时间内未显示。限定CPU线程后原断言通过。第二次29通过1失败，失败源于测试初始化脚本进入PDF内嵌页localStorage为null，改为只在主窗口初始化。断言强度保留，PDF/DOCX/Markdown下载的本地哈希逐字节比较。最终测试和独立解压运行结果见最终报告。

适用Windows回环CPU环境，未进行Ubuntu或Docker实际部署。公开主分支在核验时的功能属于已发布稳定实现，不是本轮合并实验分支。历史206项不作本轮通过数量。
