"""Create the companion documentation from final validation, without editing results."""
from pathlib import Path
import json,hashlib
ROOT=Path(__file__).resolve().parents[2];V=ROOT/'paper/v7'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    a=json.loads((V/'VALIDATION.json').read_text(encoding='utf-8'))
    assert a['status']=='PASS','Finish final visual and structural verification before completion documents.'
    policy={'research_version':'V7','course_submission_version':'V6','date':'2026-12-12',
        'scope':'New comprehensive research manuscript; prior frozen course versions remain unchanged',
        'template':'paper/final/ECG_AI_课程论文_完整研究版V6.docx','legacy_policy':'paper/version_policy.json',
        'legacy_policy_scope':'Historical frozen V6 submission; retain_v7=false refers to the superseded 2026-12-10 delivery',
        'superseding_user_request':'2026-12-12 comprehensive V7 request with unchanged V6 school formatting',
        'pages':a['pages'],'validation_status':a['status'],
        'files':[{'path':p.relative_to(ROOT).as_posix(),'sha256':sha(p),'bytes':p.stat().st_size} for p in [ROOT/'paper/draft/ECG_AI_综合科研版V7.md',ROOT/'paper/final/ECG_AI_综合科研版V7.docx',ROOT/'paper/final/ECG_AI_综合科研版V7.pdf']],
        'v6_files':json.loads((V/'TEMPLATE_BASELINE.json').read_text(encoding='utf-8'))['v6_files'],
        'preferred_delivery_directory':'D:/ECG-Experience-Runs/delivery_v7_20261212','published':False}
    (V/'VERSION_POLICY.json').write_text(json.dumps(policy,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'PAPER_V7.md').write_text(f'''# MedArtIntel 综合科研论文 V7

《心电智能分析中的节律融合与自主决策研究——基于强化学习与大语言模型的科研Agent》

[Word](paper/final/ECG_AI_综合科研版V7.docx) · [PDF](paper/final/ECG_AI_综合科研版V7.pdf) · [完整正文](paper/draft/ECG_AI_综合科研版V7.md)

V7按V6学校模板整合跨患者分类、节律融合、选择性分类、预算决策、LLM协同和策略知识研究。全文{a['pages']}页，包含11章、中英文摘要、附录、24幅图、26张原生表格、10个原生公式及24项参考文献。V1–V6及V6课程提交文件保持冻结；V7的研究版本规则见[独立版本说明](paper/v7/VERSION_POLICY.json)。

融合模型三个种子各自合并五折OOF后的Macro-F1均值±种子标准差为0.4628±0.0230；患者效用比较中DQN相对Greedy差值+0.4491，95% CI 0.2466–0.6439，Holm p=0.0074，相对Fusion差异未达显著。策略知识门槛为0/5种子及0/5外层；逐种子提取20/20完成，10条候选0条激活，有效复用尚未得到验证。各项结果的患者、心拍、种子与任务分母在正文分别说明。

- [研究结构](paper/v7/RESEARCH_STRUCTURE.md)与[贡献及边界](paper/v7/CONTRIBUTIONS.md)
- [数值证据映射](paper/v7/EVIDENCE_MAP.json)与[逐项审计](paper/v7/NUMERICAL_AUDIT.csv)
- [图表目录](paper/v7/FIGURE_CATALOG.csv)与[文献核验](paper/v7/REFERENCE_VERIFICATION.csv)
- [复现说明](paper/v7/REPRODUCIBILITY.md)、[文件与版面核验](paper/v7/VALIDATION.json)、[修订总结及内部评分](paper/v7/REVISION_SUMMARY.md)
- [作者团队科学审读](paper/v7/REVIEW_SCIENCE.md)与[原问题处理复核](paper/v7/REVIEW_RESOLUTION.md)

原始实验结果按原目录和内容哈希追溯。V7仅整合既有研究，没有新增正式训练或收费LLM实验。软件运行验证沿用正文注明日期的原记录；本次新执行的是论文构建、冻结预测与统计复算、文件一致性及逐页版面检查。完整原研究区含部分未进入紧凑公开仓库的表示、干预及逐请求工件，复现时需按[说明](paper/v7/REPRODUCIBILITY.md)准备相应来源。
''',encoding='utf-8')
    (V/'REPRODUCIBILITY.md').write_text('''# V7论文复现说明

本稿以2026年12月12日读取的主分支 `04c7fed5e1e8205e4361e671347deee1fa980c92` 为公开代码/文档基线，使用原研究目录的冻结工件补充表示、干预、迁移与LLM协同证据。V7是新研究稿；V6学校模板、作者/课程信息、原封面日期及V1–V6文件保持原样。

## 来源与环境

本机整合工作区为 `E:/医学人工智能`，最新仓库副本为 `D:/ECG-Experience-Runs/github_main_f7e38a9_20261210`，完整原研究区为 `D:/MedArtIntel_V7`。经验实验原始运行位于D盘Experience研究缓存；论文使用其已保存轻量结果。绝对路径仅用于本机定位，迁移机器时应把脚本中的ROOT、DATA、REMOTE、ORIGINAL、PUBLIC、SOURCE及完整研究根目录对应到同一内容的实际位置，并首先核对EVIDENCE_MAP中的SHA-256。

数值复算使用工作区原Python环境的NumPy、pandas、scikit-learn、SciPy。文档构建使用Python、lxml、Pillow、python-docx、pypdf、pdfplumber；绘图使用Matplotlib，中文示意图采用宋体，英文NSVF数据图采用DejaVu Sans。原生数学转换额外使用 `latex2mathml==3.81.1` 和本机Office的 `MML2OMML.XSL`。目录更新和最终PDF导出需要Windows Microsoft Word；逐页栅格化使用Poppler。辅助工具目录在 `D:/ECG-Experience-Runs/v7-paper-tools`，不改变应用训练环境依赖。

## 数值复核

```powershell
.\\.venv\\Scripts\\python.exe -B paper/tools/audit_comprehensive_v7_numbers.py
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
''',encoding='utf-8')
    (V/'REVISION_SUMMARY.md').write_text(f'''# V7研究整合与质量记录

日期：2026年12月12日。公开基线：`04c7fed5e1e8205e4361e671347deee1fa980c92`。

## 研究与版本

V7围绕RQ1–RQ4重组为11章综合研究论文，新增预算决策、策略知识、经验验证与LLM协同的连续论证；保留分类与节律研究的患者协议。新稿共{a['pages']}页、24图、26张原生表、10个原生公式和24项参考文献。V6课程提交稿及更早冻结版本保留，V7独立保存。学校模板样式XML、原封面身份/课程/日期、三节页面与原页脚沿用V6。

数值核验复算24组保存预测和60组患者配对统计，主证据映射收录{a['numerical_evidence_records']}项记录及{a['source_hashes_verified']}个冻结来源。310行正式评价、110项消融重训、210项开发敏感性、50项奖励确认和70项风险训练分别按原任务登记核对，没有把运行数改称独立患者数。

INCART目标域32名患者按8/6/4/4/10分配互斥角色，最终评价10名患者，源策略限单个fold0。后续经验提取20/20完成，但共享8名发现患者和原6名验证患者；10候选0激活，同阶段跨种子复现未达门槛。策略知识门槛0/5种子、0/5外层保持原结论。六患者精确双侧检验的最小p=0.03125，高于10项Holm首阈值0.005，0激活不能解释为所有知识均不存在。

各轮LLM任务、操作、请求、首次/恢复成功及分类分母分别呈现。后续48项真实协同任务来自4个固定心拍，224次请求与223次结构生成操作并非48名患者。Hybrid减少语言请求但工具成本上升，未合并解释为总资源成本下降。

## 排版与图表修订

模板克隆保留原样式和页面，原生表格去除误继承的全行加粗，六列表恢复正常数值排布；公式转换处理argmax及显式乘法，避免原始TeX残留和系数/指示函数粘连。流程箭头绕过中间节点。RL数据图按NSVF重新筛选原始行，分开协议及训练/推理条件，避免复用跨协议平均图。旧科研图和原数据不覆盖。

目录由Word真实更新；最终PDF逐页检查，结构、数值和版面状态以[VALIDATION.json](VALIDATION.json)及[VISUAL_REVIEW.json](VISUAL_REVIEW.json)绑定的文件哈希为准。作者团队科学审读提出3项Major及4项Minor，原7项均已处理；审读成员参与部分章节写作，因此不作为外部盲审。后续图表口径与最终修订复核另行绑定最终稿。

## 内部自评

该分数是作者团队的整理质量判断，不是外部同行评审、投稿接收概率或临床有效性评分。

|维度|得分/满分|依据与扣分项|
|---|---|---|
|科学问题与研究主线|13/15|四个问题与章节/结论对应；历史分类、独立经验环境与统一主线之间仍有协议分段|
|相关工作与理论基础|8/10|24项真实来源覆盖分类、可靠性、RL、迁移与Agent；系统性比较和更新文献覆盖仍可扩展|
|研究方法与创新性|17/20|受控融合、预算决策、职责分工及知识检验形成方法实证；主要算法已有，知识有效复用未被证实|
|实验设计与统计严谨性|17/20|患者隔离、受控消融、配对bootstrap及Holm；单个外部源拆分、F支持和完整种子不确定性仍受限|
|研究结果与综合讨论|13/15|同时讨论效用、成本、覆盖与负面结果；缺少更广泛患者和临床工作流对照|
|科研证据与可复现性|9/10|预测及统计复算、来源哈希、图表CSV和脚本；紧凑公开仓库未包含全部原始研究缓存|
|学术语言与排版|9/10|原V6模板、原生表/公式、真实目录和全页检查；长篇综合稿仍可按目标期刊压缩重组|
|合计|86/100|按现有证据给分，不以预设分数作为通过条件|

## 后续研究与投稿范围

可作为完整综合研究稿继续审阅或按课程要求使用。正式期刊投稿仍需按具体期刊篇幅和报告规范重组，作者最终确认署名、机构、资助、利益冲突及数据库使用要求。科学上优先扩大独立患者、稀有类别支持和经验验证规模，加入自动定位/实时条件，以及更多独立患者的匹配LLM协同实验。

本次结果整理没有新增训练或收费API实验；软件运行性沿用日期明确的原验证。本地V7文件准备不等于已推送GitHub、部署服务器、完成外部同行评审或通过临床验证。
''',encoding='utf-8')
    engineering=ROOT/'docs/engineering/PAPER_V7_VERIFICATION_20261212.md'
    engineering.parent.mkdir(parents=True,exist_ok=True)
    engineering.write_text(f'''# 2026年12月12日V7文档核验

范围：科研论文与入口文档。没有修改应用、训练配置、模型或原实验结果；没有新的API调用。应用206项测试等记录属于2026年12月10日，不能作为今天重新运行的结果。

## 观察到的问题与修复

- 表格数据行全粗：表格段落模板首run来自表头，直接复制继承w:b。生成器清除普通V3Table run的w:b/w:bCs，仅首行加粗；六列表等宽并采用2pt内边距，保留原10.5pt/14pt样式。
- 原生公式残留argmax及乘法粘连：数学转换前规范argmax为operatorname，并将指示函数前的细空格改为显式乘号；生成器与验证器均拒绝OMML文本中的原始反斜线。
- 流程跨节点箭头：非相邻同排连接改从节点外侧留白绕行，逐图及最终PDF复核。
- 既有RL图口径混合：改从冻结NSVF原行重绘，探针固定seed42后等折平均，干预固定fold0并提供随机控制，INCART保留单来源拆分。独立转录检查匹配806行、10,395格，旧图及原始数据保持不变。
- 两处章末过渡语形成近空白页：删除重复的章节连接句，不删实验、数值或论证；Word重新更新目录与PDF。

## 实际执行

```powershell
.\\.venv\\Scripts\\python.exe -B paper/tools/audit_comprehensive_v7_numbers.py
.\\.venv\\Scripts\\python.exe -B paper/tools/v7_figures.py
.\\.venv\\Scripts\\python.exe -B paper/tools/v7_protocol_figures.py
.\\.venv\\Scripts\\python.exe -B paper/tools/v7_intervention_figure.py
.\\.venv\\Scripts\\python.exe -B paper/tools/v7_plot_audit.py
python -B paper/tools/assemble_comprehensive_v7.py
python -B paper/tools/build_comprehensive_v7.py
powershell -File paper/tools/word_export.ps1 -InputDocx <独立临时副本> -OutputPdf <临时PDF> -UpdateCopy
python -B paper/tools/finalize_v7_fields.py <目录已更新副本>
powershell -File paper/tools/v7_word_export.ps1 -InputDocx <只读导出副本> -OutputPdf <最终PDF>
python -B paper/tools/validate_comprehensive_v7.py --render
python -B paper/tools/validate_comprehensive_v7.py
```

`python`文档命令在本机实际使用Codex bundled Python绝对路径，版本依赖及D盘辅助目录见论文复现说明。Word使用D盘唯一命名副本避免只读保存冲突；仅迁移字段缓存并按图片内容哈希恢复关系。

最终结果：{a['status']}，{a['pages']}页，11章、24图、26表、10公式、24参考文献；136条数字目录均与实际打印页码匹配。24组保存预测、60组患者配对统计复算通过；{a['numerical_evidence_records']}条数值证据、{a['source_hashes_verified']}个来源哈希通过。V6学校样式XML逐字节一致，42份两工作区冻结版本文件保持原哈希。

每个最终页面都已渲染并按页检查；VISUAL_REVIEW和VALIDATION绑定实际DOCX/PDF哈希。科学审读为作者团队审读，不是外部盲审。内部自评分86/100，分项与限制见REVISION_SUMMARY。GitHub推送、服务器部署、额外训练及临床有效性不在本次实际执行范围。
''',encoding='utf-8')
    print('Wrote PAPER_V7 and companion reproduction, revision, version documents.')
if __name__=='__main__':main()
