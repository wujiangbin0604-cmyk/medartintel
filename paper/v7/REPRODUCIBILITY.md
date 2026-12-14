# 当前复现入口

以[复现审计](../../REPRODUCIBILITY_AUDIT.md)为准。下文绝对路径为历史来源定位。

# V7论文复现说明

本稿以2026年12月12日读取的主分支 `04c7fed5e1e8205e4361e671347deee1fa980c92` 为公开代码/文档基线，使用原研究目录的冻结工件补充表示、干预、迁移与LLM协同证据。V7是新研究稿；V6学校模板、作者/课程信息、原封面日期及V1–V6文件保持原样。

## 来源与环境

本机整合工作区为 `E:/医学人工智能`，最新仓库副本为 `D:/ECG-Experience-Runs/github_main_f7e38a9_20261210`，完整原研究区为 `D:/MedArtIntel_V7`。经验实验原始运行位于D盘Experience研究缓存；论文使用其已保存轻量结果。绝对路径仅用于本机定位，迁移机器时应把脚本中的ROOT、DATA、REMOTE、ORIGINAL、PUBLIC、SOURCE及完整研究根目录对应到同一内容的实际位置，并首先核对EVIDENCE_MAP中的SHA-256。

数值复算使用工作区原Python环境的NumPy、pandas、scikit-learn、SciPy。文档构建使用Python、lxml、Pillow、python-docx、pypdf、pdfplumber；绘图使用Matplotlib，中文示意图采用宋体，英文NSVF数据图采用DejaVu Sans。原生数学转换额外使用 `latex2mathml==3.81.1` 和本机Office的 `MML2OMML.XSL`。目录更新和最终PDF导出需要Windows Microsoft Word；逐页栅格化使用Poppler。辅助工具目录在 `D:/ECG-Experience-Runs/v7-paper-tools`，不改变应用训练环境依赖。

## 数值复核

```powershell
.\.venv\Scripts\python.exe -B paper/tools/audit_comprehensive_v7_numbers.py
```

脚本读取12组历史测试/验证CSV及12组四模型三种子的OOF预测，重新计算混淆矩阵和分类指标；不打开原始测试数组、不训练模型。原统计实现被置于隔离命名空间中，唯一输出重定向为 `paper/v7/RL_RECOMPUTATION.json`，复算60组患者配对比较及30个方法组。患者内先平均训练种子，随后执行5000次患者bootstrap、Wilcoxon及统一60项Holm校正。

绘图脚本运行后执行 `python -B paper/tools/v7_plot_audit.py`，独立将8张重绘数据图的806行、10,395个数值单元与原始JSON pointer或CSV行逐项匹配，并合入主证据表。该检查验证筛选和转录，不新增模型评价或显著性检验。

`EVIDENCE_MAP.json`和`NUMERICAL_AUDIT.csv`记录论文位置、指标、数值、来源哈希、协议、分母、统计方法及源码。`source_snapshots/bundle_manifest_baseline_04c7fed.json`保存论文引用的软件工件清单基线；后续论文文件更新不应改变该历史计数证据。新图的原行筛选、聚合和来源见 `figures/protocol/catalog.json`，该目录CSV为重绘数据，不是新的实验运行。

## 论文与图表构建

依次执行以下脚本，普通Python和文档Python应分别具备上述依赖：

```powershell
python -B paper/tools/v7_figures.py
python -B paper/tools/v7_protocol_figures.py
python -B paper/tools/v7_intervention_figure.py
python -B paper/tools/assemble_comprehensive_v7.py
python -B paper/tools/build_comprehensive_v7.py
```

`parts/`是完整章节源稿，合并脚本处理图号、引用编号及便携图片路径。构建脚本从冻结V6的ZIP包出发，沿用真实段落角色与三节页面设置，保留 `styles.xml`、原媒体和页脚，并生成原生Word表格和OMML公式。不要从空白Word文档重建模板。

在D盘建立具有唯一文件名的临时DOCX副本，用 `paper/tools/word_export.ps1 -UpdateCopy` 更新目录和字段，再执行：

```powershell
python -B paper/tools/finalize_v7_fields.py D:/临时目录/字段已更新的副本.docx
```

随后把合并字段后的正式DOCX复制为另一个唯一命名临时文件，用 `v7_word_export.ps1` 只读导出PDF，再将PDF复制回 `paper/final/ECG_AI_综合科研版V7.pdf`。字段迁移仅吸收Word更新的正文/目录缓存，图片关系按内容哈希映射，重新保留原模板样式和节设置；直接用Word另存整包会改变部分模板部件。

```powershell
python -B paper/tools/validate_comprehensive_v7.py --render
python -B paper/tools/validate_comprehensive_v7.py
```

最终PDF以96 dpi逐页渲染，四页检查图按原像素排布。必须目视检查全部最终页面后，才在 `VISUAL_REVIEW.json` 记录实际页号及本次DOCX/PDF哈希；该文件是人工/作者团队视觉检查记录，不由通过断言自动推导。验证器检查全章节、目录页码、26张原生表逐格一致、24幅嵌入图、10个公式、24项引用、页外对象、源哈希及V6冻结哈希。文件变化后旧视觉记录不能继续作为通过证据。

## 复现范围

本次没有重训正式模型、没有发送新的收费LLM请求，也没有改写原始实验目录。重新训练应遵循各专题原始配置和计算预算，不能用本次统计复算替代。真实LLM研究依赖各轮已保存响应与完整失败分母；接口名称为原记录中的模型别名。本轮不要求API密钥，分发文件不应包含密钥、私有环境文件或下载的书籍全文。

紧凑公开仓库未包含全部原始ECG、所有训练缓存或完整原研究区。仅有论文配套文件可核查正文、表格、图表、来源记录及内容哈希；重新独立计算全部原始统计仍需要映射表列出的原预测和原研究工件。V6原课程版本的运行与提交说明继续见PAPER_V6.md；Windows、浏览器及模型加载验证采用正文明确日期的历史记录，本次没有重新测量应用运行性能、服务器部署或临床效果。
