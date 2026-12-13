# V7的V6模板使用契约

参考为 `paper/final/ECG_AI_课程论文_完整研究版V6.docx`，SHA-256为 `267236cc0974f119660858ea4287771f19c2ac5a335e29c1bb774e6a357314ef`，50页、3节。其Word、PDF、Markdown与最新主分支相同，所有原件冻结。包清单、逐段角色及精确节/样式XML见TEMPLATE_BASELINE.json。2026年12月10日已检查原件全部50页，图像证据在原qa/v6_header_fix_20261210与D盘reference-render。

V7从该包克隆，保留学校红色校名图、封面作者/学号/学院/专业/年级/教师/课程和原日期，原有V1–V6文件不覆盖。可改封面题目与副标题、摘要题目、论文内容及对应篇眉短题；不添加新的学校模板。原封面段落0–20为保留结构，只编辑5和6的标题文字槽位。整合稿新增第1–11章、双语摘要、参考文献与附录。

页面保持A4竖向：11906×16838 twip，上/左1417、下/右1134，页眉680、页脚567。保留原3节geometry与页码重启：封面、Roman前置部分、Arabic正文。原Word文件已使用IF/PAGE字段切换奇偶篇眉；原页眉横线、页码字段、页脚、设置与节引用不改。仅原篇眉题目文字替换为新短题。

保留word/styles.xml逐字节，沿用V3Title/V3Subtitle/V3AbstractHeading/V3TOCHeading/V3Body/V3English/V3Chapter/V3Heading2/V3Heading3/V3Caption/V3Table/V3Reference/V3Figure/V3Equation及TOC1–3等真实模板角色。正文为小四宋体/Times New Roman，固定20pt行距、24pt首行；章18pt黑体、节16pt黑体、三级15pt黑体；标题另页，目录20pt。英文摘要沿用12pt/16pt；表格10.5pt/14pt，参考10.5pt/17pt悬挂21pt，图注10.5pt/16pt。正文默认run从真实普通正文取样，禁止继承引用上标的小字号。除真实引用之外不增加上标。

表采用V6真实tablePr，保留三线表无左右边框设计，复制原表格段落样式，控制至6列并按页面宽度布置；首行重复，行不拆分。长表允许自然跨页；不为压缩页数降低字号。图片使用真实V3Figure段落组件，最大6.35in宽/4.6in高，保持长宽比和图注相邻。新图采用独立media文件名与内容哈希，保留全部原有媒体，避免旧关系目标重编号导致误图。

原有60个包部件中，document.xml、document.xml.rels、Content_Types和含新篇眉题目的header可改；样式、编号、原媒体、页脚、封面关系、主题、字体表及其他原部件一律保留。生成前后比较所有保留部件。公式用原生OMML，LaTeX经MathML转Office Math，不放公式截图。引用按V6 GB/T7714顺序编码，以真实来源元数据生成并核对正文引用。章节、图表、公式按章节编号；目录是可更新的Word字段。

字段由Word在独立副本中刷新，只移植刷新后的document.xml目录缓存与必要关系，避免整个包保存改变冻结样式与原媒体。最终用Word只读导出PDF。每页渲染在D盘临时目录，逐页检查；检查正文小四宋体、目录缓存/打印页码、图表无截断、无异常空白页、无乱码，重新检查三节和原V6哈希。
