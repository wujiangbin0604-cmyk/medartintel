# GitHub 版本与运行核验 · 2026年12月10日

## V6 格式修复

当前论文继续使用V6：50页、26幅图、25张表、7个可编辑公式和16条参考文献。已将交替页眉中的“本科生毕业设计（论文）”统一为“福州大学医学人工智能课程论文”。仅Word包的两个页眉XML部件变化；正文、公式、图片及其余部件与备份逐字节一致。原生Word只读导出后，50页正文区域与原PDF渲染逐像素一致，全部50页已目视复查。57项目录页码、25张表与源稿、135处研究数值均通过。

- [V6提交索引](PAPER_V6.md)
- [本版完整性检查](paper/qa/v6_header_fix_20261210/check.json)
- [逐页检查记录](paper/qa/v6_header_fix_20261210/visual_review.json)
- [原件与当前文件SHA-256](paper/version_policy.json)

## GitHub 版本检查与本次发布范围

[公开仓库](https://github.com/wujiangbin0604-cmyk/medartintel)主分支在本次推送前核验时为`f7e38a956e651efec89b8e6f8f2d956dd1999cbb`。本地E盘工作区基线为`871f1eee0225538648732bbd18ead2d68ce6c2cf`，主分支比该基线多18次提交。两者尚未完整同步：主分支已有更新的RL/Agent、LLM结构化通信与预算管理功能；E盘另有本次Experience Lab、五种子经验研究及20项独立提取补充，尚未发布到主分支。推送前主分支论文入口为V7，V6页眉尚未修正；本次发布将论文入口恢复V6并替换修正版。经验研究补充不在本次推送范围，不能称GitHub已经包含本次全部最新成果。

在D盘实际克隆上述主分支，建立本地`codex/v6-readiness-20261210`分支，保留全部较新功能，完成启动依赖修复、V6论文与版本入口，并按用户要求移除12个被替代的V7论文、源稿、排版工具和验收文件。功能代码中沿用的历史版本名及科研结果不作为论文版本删除。本次获用户明确授权向主分支发布上述范围；保持原有提交历史及E盘工作区。经验研究与主分支的新接口、共享API预算管理仍需合并适配，本次发布未包含该整合。

本地核验目录：`D:/ECG-Experience-Runs/github_main_f7e38a9_20261210`。

## GitHub 最新代码的实际运行检查

|检查|结果|证据|
|---|---|---|
|Python完整回归|206项通过，另11个子测试通过，0失败|[pytest日志](reports/runtime_check_20261210/github-main-python.log)|
|前端TypeScript|通过；使用与主分支锁文件哈希相同的依赖|[类型检查日志](reports/runtime_check_20261210/github-main-typecheck.log)|
|生产页面与真实API|4项浏览器检查通过，含390px移动布局|[浏览器日志](reports/runtime_check_20261210/github-main-browser.log)|
|最终文件与模型|2894个工件哈希通过；48条ECG、6个正式模型、60个研究模型、120组拒识阈值|[启动验收](reports/runtime_check_20261210/github-main-final-launcher.log)|
|升级依赖故障回归|修复前2失败1通过；修复后3通过，已纳入206项完整回归|[修复前](reports/runtime_check_20261210/launcher-before.log)、[修复后](reports/runtime_check_20261210/launcher-after.log)|

浏览器实际验证了`/agent`执行固定融合工具、真实数值证据、报告和分类完成状态；Double-DQN实际Q值与同拍策略路径；`/rl-lab`和`/agent-lab`保存的实验图；以及工作台、检测页、实验页、节律实验室和游戏旧路由。真实六模型健康检查通过，无页面JavaScript错误。仅使用离线策略、已保存模型与工件，本次核验新增外部LLM请求数为0。

发现并修复的根因：`deploy/local.py`仅检查旧依赖，遗漏新运行程序必需的`gymnasium==1.4.0`，使V6旧环境误判为Ready，实际导入最新应用却报`ModuleNotFoundError: gymnasium`。运行依赖清单本已有该包，现将精确版本加入启动依赖门控，缺失或版本不符时正常触发已有安装流程。新增永久回归`tests/test_local_runtime_dependencies.py`，未降低Schema校验或更改科研协议。

完整pytest初次运行的4项失败来自干净克隆不含的研究开发池`development.npz`，与页面运行无关。补充本机既有、SHA-256相同的104,581,198字节开发池数组后完整通过；没有跳过测试、重新训练或读取原始测试集`test.npz`。[开发池工件记录](reports/runtime_check_20261210/research-fixtures.json)。普通页面和模型验收无需该训练数组。

## 验证命令与边界

本次在Windows、Python3.12运行，沿用原固定版本模型依赖；仅将主分支新增Gymnasium与TensorBoard依赖安装到D盘独立目录，未改动E盘虚拟环境。Python验证命令为：

```powershell
# 在D盘主分支核验目录，使用已经准备的隔离依赖
$env:PYTHONPATH = 'D:/ECG-Experience-Runs/deps-github-check'
$env:ECG_LLM_MAX_REQUESTS = '0'
$env:ECG_LLM_API_KEY = ''
$env:OPENAI_API_KEY = ''
& 'E:/医学人工智能/.venv/Scripts/python.exe' -B -m pytest -q --basetemp D:/ECG-Experience-Runs/pytest-github-main-20261210
& 'E:/医学人工智能/.venv/Scripts/python.exe' -B deploy/local.py --check
```

前端在该克隆的`web/frontend`执行`npm run typecheck`；浏览器通过E盘`web/frontend/playwright.github-check.config.ts`启动D盘生产服务，执行`npx playwright test --config playwright.github-check.config.ts`。主分支生产dist未重新生成，实际运行的是GitHub交付的构建。测试依赖通过同哈希锁文件核对后复用；不是重新下载安装全部Python/npm依赖的冷启动验收。

已确认此Windows环境可运行。未执行Ubuntu/Docker构建或远程服务器部署；本次未重新验证真实LLM服务可用性，也未将旧实验的历史API成功率当成本次在线验证。79条pytest警告为既有pandas/Starlette弃用和Gymnasium无界观察空间提示，完整日志保留。

本次主分支发布范围为V6论文、旧V7论文内容移除、启动依赖修复及核验记录，基于上述已验证主分支作快进更新。经验研究补充继续在E盘和D盘交付目录单独保存，未包含在本次公开推送中。Windows验证不代表服务器已部署。
