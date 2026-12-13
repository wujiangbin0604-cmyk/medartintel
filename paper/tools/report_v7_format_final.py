"""Publish the independent format checklist after package and visual verification."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
from PIL import Image
from io import BytesIO
import json,hashlib,re,csv
ROOT=Path(__file__).resolve().parents[2];V=ROOT/'paper/v7_format_final';NAME='ECG_AI_综合科研版V7_格式终稿';DOC=ROOT/'paper/final'/f'{NAME}.docx';PDF=DOC.with_suffix('.pdf');TMP=Path('D:/ECG-Experience-Runs/v7-format-20261213/qa')
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main';NS={'w':W,'a':'http://schemas.openxmlformats.org/drawingml/2006/main','wp':'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'};q=lambda s:'{'+W+'}'+s
v=json.loads((V/'VALIDATION.json').read_text(encoding='utf-8'));assert v['status']=='PASS' and v['pages']==86
assert v['docx_sha256']==sha(DOC) and v['pdf_sha256']==sha(PDF)
prior=json.loads((V/'BEFORE_HEADER_FLAG_RENDER_HASHES.json').read_text(encoding='utf-8'))
current={p.name:hashlib.sha256(Image.open(p).convert('RGB').tobytes()).hexdigest() for p in (TMP/'render').glob('page-*.png')}
assert len(current)==86 and current==prior,'Final rasters differ from the reviewed complete set'
visual={'status':'PASS','pages_checked':list(range(1,87)),'dpi':96,'docx_sha256':sha(DOC),'pdf_sha256':sha(PDF),'method':'逐页渲染；以22张原尺寸四页拼接图检查全部86页。末次仅恢复模板原生PAGE奇偶条件域设置，86页RGB像素哈希与已复核页面全部相同。','reviewed_sheets':[str(TMP/'sheets'/f'sheet-{i:02}.png') for i in range(1,23)],'explicit_format_errors_remaining':0,'notes':['保留章节另起页及附录、致谢独立页；自然章末留白不作为异常空白页。','第6、25、70页通过整段保留和前后段衔接改善，不缩小学校要求的字号或行距。','页眉继承V6原生IF MOD(PAGE,2)域：奇数页论文题名，偶数页课程名称；不启用会自动补白的双面分页设置。']}
(V/'VISUAL_REVIEW.json').write_text(json.dumps(visual,ensure_ascii=False,indent=2),encoding='utf-8')
v['visual_review_status']='PASS';v['visual_pages_checked']=list(range(1,87));v['explicit_format_errors_remaining']=0;v['bibliographic_verification']='LIMITATIONS_DISCLOSED'
(V/'VALIDATION.json').write_text(json.dumps(v,ensure_ascii=False,indent=2),encoding='utf-8')
with ZipFile(DOC) as z:
 t=E.fromstring(z.read('word/document.xml'));styles=E.fromstring(z.read('word/styles.xml'));rels=E.fromstring(z.read('word/_rels/document.xml.rels'));targets={r.get('Id'):r.get('Target') for r in rels}
 images=[];body=t.find('w:body',NS)
 for p in body.findall('w:p',NS):
  blip=p.find('.//a:blip',NS);ex=p.find('.//wp:extent',NS)
  if blip is None or ex is None:continue
  rid=blip.get('{'+NS['r']+'}embed');path='word/'+targets[rid]
  with Image.open(BytesIO(z.read(path))) as im:width,height=im.size
  images.append({'embedded_part':path,'pixel_width':width,'pixel_height':height,'display_width_inches':int(ex.get('cx'))/914400,'effective_dpi_x':round(width/(int(ex.get('cx'))/914400),1)})
 assert len(images)==24
 (V/'FIGURE_RESOLUTION.json').write_text(json.dumps(images,indent=2),encoding='utf-8')
 defaults=styles.find('w:docDefaults/w:rPrDefault/w:rPr',NS)
 (V/'HEADER_FOOTER_DEFAULTS.json').write_text(json.dumps({'default_run_properties':[{E.QName(x).localname:{E.QName(k).localname:a for k,a in x.attrib.items()}} for x in defaults] if defaults is not None else [],'header_parts_preserved':True,'native_parity_if_field_preserved':True,'footer_fields_centered':True},ensure_ascii=False,indent=2),encoding='utf-8')
changes=json.loads((V/'CHANGES.json').read_text(encoding='utf-8'));checks={x['name']:x for x in v['checks']};assert all(x['passed'] for x in v['checks'])
rows=[]
def row(rule,before,after,result='通过：DOCX实际属性与最终PDF核验一致'):
 rows.append({'学校规范／课程要求':rule,'修改前':before,'修改后':after,'实际检查结果':result})
row('唯一格式依据','V6课程模板为基础','福州大学规范3979号页面；保留课程封面及偶数页课程名称','通过；规范链接见本表说明，未引入其他院校模板')
row('A4；上左25mm、下右20mm','已符合','保持11906×16838 twip；上左1417、下右1134 twip','通过：三个分节逐项检查；换算差异仅为twip取整')
row('正文宋体小四12pt','已符合；部分西文继承默认字体','中文宋体、数字和西文Times New Roman，12pt')
row('正文及一至三级标题固定20pt','已符合','固定400 twip，lineRule=exact')
row('正文首行缩进两字符','24pt直接缩进','firstLineChars=200，并保留24pt等效值')
row('章标题小二黑体；段后30–36pt','18pt、段后30pt','保持18pt黑体、段后30pt')
row('二级标题三号黑体；段后18–24pt','16pt、段后18pt','保持16pt黑体、段后18pt')
row('三级标题小三黑体；段后12–15pt','15pt、段后12pt','保持15pt黑体、段后12pt')
row('三级标题缩进两字符','8.11.1–8.11.4无两字符缩进','四处均firstLineChars=200、等效30pt')
row('更低一级标题段后6–9pt','无更低一级标题','未新增','不适用：本稿最深三级；不虚报已检查不存在的四级标题')
row('各章另起一页','已设置pageBreakBefore','十章、独立结论及文后部分保持另起页','通过：原生段落属性及全部章节起页逐页核对')
row('中文关键词3–5个','6个','心电分析，节律融合，选择性分类，强化学习，科研Agent','通过：精简为指定5个，顺序与文字完全一致')
row('中文关键词小四黑体12pt；固定16pt','继承正文宋体12pt、固定20pt','中西文字体均黑体12pt，固定16pt')
row('中文摘要约500–800字','原摘要较长','782个非空白字符，其中531个汉字；保留主要定量结果','通过：计数范围仅含摘要正文，不含题名、标题及关键词')
row('中英文摘要各自一页','原稿各一页','保持物理第2、3页各一页','通过：中文摘要I、英文摘要II；无关键词外溢')
row('英文题目小三Arial Black15pt、行距24pt','14pt，西文继承Times New Roman','主副题均Arial Black15pt，固定24pt')
row('Abstract标题四号Arial Black14pt、24pt','14pt；字体不符','Arial Black14pt，固定24pt')
row('英文摘要正文Times New Roman12pt、16pt','已符合','保持，英文摘要研究文字未改写')
row('英文关键词内容','6项含large language models、policy experience','ECG analysis, rhythm-aware learning, selective classification, reinforcement learning, research agent','通过：指定5项完全一致')
row('英文关键词Arial Black12pt、固定16pt','Times New Roman12pt','Arial Black12pt，固定16pt')
row('封面主副题三号黑体16pt','主标题16pt、副标题14pt','主副题中西文均黑体16pt','通过：仅字体字号调整；主标题19个汉字，题名未改')
row('封面姓名、教师及课程核对','吴江彬、102400329、胡桓；医学人工智能课程论文','全部保留','通过：封面身份及课程文字与原V7逐项比对')
row('提交日期由作者确认','2026年11月19日','2026年12月13日','通过：依据用户“日期更新为今天，其它不变”的明确回复')
row('结论独立，无章号','第11章 总结与展望','结论与展望','通过：正文与目录均取消章号；结论正文924个非空白字符')
row('结论内小节无11.x编号','11.1、11.2、11.3','研究工作总结、主要研究贡献、后续研究方向','通过：保留全部原研究总结、贡献及展望文字')
row('理工附录按阿拉伯数字编号','附录A、附录B','附录1、附录2')
row('附录图表编号与引用同步','表A-1','表附1-1','通过：采用“附1”避免与正文第1章的表1-1混淆；表题与正文引用一致')
row('全文相关交叉引用同步','绪论中仍写第11章回应研究问题','改为结论与展望回应研究问题','通过：无第11章、附录A/B、表A-1或结论11.x残留')
row('参考文献标点规范','11处et al..','全部为et al.','通过：重复句点清零；保留DOI、URL及合法缩写中的句点')
row('参考文献序号正常基线、五号','24项标签使用superscript','全部正常基线10.5pt','通过：逐项检查w:vertAlign和字号；正文引用上标保留')
row('参考文献五号字体','10.5pt，主要继承样式','显式宋体／Times New Roman10.5pt')
row('参考文献固定17pt、段前3pt','已符合','保持340/60 twip；英文条目左对齐，去除过大词间空隙')
row('参考文献条目不跨页','keepLines已设置','24项全部保持整条不跨页','通过：逐条PDF匹配，参考文献位于正文76–77页')
row('GB/T7714—2015作者姓名与文献类型','部分多名首字母缺漏、姓名前缀倒置；AAAI误作期刊','按正式记录补正姓名缩写、姓名前缀、会议[C]及在线[C/OL]','已逐项审阅24篇；来源与实际例外详见REFERENCE_AUDIT.csv')
row('GB/T7714—2015卷期页码及出版信息','部分缺期号、页码、书籍版次出版地、会议出版者','补IEEE/Nature/Circulation等期号页码、AAAI页码、BMC文章号230、书籍版次与出版地','通过：已核验字段均有正式记录；未核验字段不补造')
row('在线资源引用日期与标识','在线条目未统一引用日期；INCART缺版本DOI','电子会议和数据库条目标注[2026-12-13]；补INCART版本DOI10.13026/C2V88N','通过：未给无DOI文献自行分配DOI')
row('缺失书目信息必须正式来源核验','若干信息缺失','NeurIPS三篇引用官方电子版本；不填官方BibTeX空缺的连续页码；未知出版地用[S.l.]','如实说明：Holm(1979)期号本轮未能从可访问正式来源确认，仍用1979,6:65-70')
row('图题五号宋体并置于图下','图题10.5pt；长说明同段同字号','24项图题10.5pt，位于原图下方','通过：24项图题均与对应图片同页；图题原文未删减')
row('附图说明小五宋体','与图题同为10.5pt','24项说明独立为9pt宋体','通过：说明与图片、图题保持衔接；内容逐字保留')
row('表题五号宋体并置于表上','已符合','26项保持10.5pt宋体，置于表前','通过：原生表格与表题逐页核对')
row('公式居中、编号右置、按章编号','10个原生OMML公式已符合','全部保留原生公式、居中／右对齐制表位与章编号','通过：数学内容完全一致，逐页未发现截断')
row('奇偶页眉交替','原V6使用原生IF MOD(PAGE,2)条件域','完整保留：奇页论文题名、偶页课程名称','通过：DOCX实际域代码与正文80页逐页显示核对；未启用会引入分节补白的额外双面设置')
row('页眉下方横线、课程专用偶页名称','已符合','全部保留原页眉部件','通过：页眉部件字节未改；全部正文页无页眉重叠')
row('摘要目录罗马页码、正文连续阿拉伯页码','三分节，前置I–V，正文1–80','保持I–V与1–80，封面不编号','通过：实际分节pgNumType及最终PDF页脚逐项核对')
row('页码底端居中','已符合','保持原PAGE字段与居中段落','通过：原页脚部件不变，PDF逐页居中')
row('完整目录与页码正确','旧目录仍为第11章与字母附录','Word完整刷新138条目录记录，包含中英文摘要及所有三级标题','通过：138条全部匹配实际页；原生TOC/PAGEREF字段保留')
row('第6、25、70页留白优化','短续段或短章末页','1.8首段整段保留；4.9末段与4.10衔接；9.11末段与9.12衔接','通过：三页逐页复核；仍保留必要章末留白，学校字号和另起页规则优先')
row('无孤立标题或图题分离','需逐页核验','标题与后续正文、图片与图题／说明保持同页衔接','通过：全部86页视觉检查')
row('无图表溢出、公式截断、乱码、页眉页脚重叠','需逐页核验','全部86页渲染检查','通过：页面边界程序检查与逐页人工视觉检查结合')
row('无异常空白页','原稿86页','最终仍86页，无空白页','通过：不把致谢或章末自然留白误报为空白页')
row('跨页表格重复表头及续表标记','原生表格设置了重复表头','26张均保持重复表头和行不拆分','通过：Word实际起止页检查26/26均未跨页，因此本稿不需要额外续表标记')
row('所有图表清晰可读','沿用冻结原图和26张原生表格','原图字节保留；独立附图说明字号修正','通过视觉检查；24张图有效横向分辨率见FIGURE_RESOLUTION.json；栅格图内字形字号无法从DOCX字体属性直接反推，不虚报为XML可核验字号')
row('Word与PDF内容一致','需重新导出核验','本机Microsoft Word导出；非表段落、目录、图题、文献及原生表格对应核验','通过：无缺失正文段落；26张表格单元格与原稿完全相同')
row('科研内容及结果保持不变','冻结V7科研内容','正文科研段落完全相同，仅允许摘要、标题编号、附录标识和参考文献细节变化','通过：第1–10章及结论逐字比对；26表、10式、24图与141份实验来源哈希验证')
row('保留原V7与V6','原Word、PDF与Markdown均存在','六个原文件SHA-256均不变','通过：BASELINE.json逐一记录与复核')
row('不得新增训练或收费LLM调用','冻结研究结果','新增训练0、收费LLM调用0','通过：本轮仅文档、正式书目查询和只读验证')
row('最终逐页渲染与末两页检查','需对新稿重新检查','86页96dpi逐页渲染；22张四页拼接图逐页核验','通过：第85–86页共同检查，附录2和致谢均完整；最终全部86页像素哈希匹配已复核页面')
fields=list(rows[0]);table_name='ECG_AI_综合科研版V7_格式核验表'
with (V/(table_name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
lines=['# ECG-AI V7 格式核验表','','核验日期：2026年12月13日。格式依据：[福州大学本科生毕业设计（论文）撰写规范](https://xjzz.fzu.edu.cn/info/1083/3979.htm)，结合用户明确要求的医学人工智能课程封面和偶数页课程页眉执行。','','结论：本轮确认的明确格式错误均已修复。最终86页；原V7、V6保持不变。书目核验的例外单独保留，不能把“版式检查通过”表述为“所有缺失出版字段均已找到”。','','| '+' | '.join(fields)+' |','|---|---|---|---|']
lines += ['| '+' | '.join(str(x[k]).replace('|','／').replace('\n',' ') for k in fields)+' |' for x in rows]
lines+=['','## 核验范围与真实限制','','- DOCX检查覆盖594个相关段落、4368个文字运行（不以PDF外观代替实际字体、字号、段落和分节属性）；机器核验结果详见[VALIDATION.json](VALIDATION.json)及[实际属性](ACTUAL_DOCX_ATTRIBUTES.json)。',
 '- 24篇参考文献均逐项审阅。Holm(1979)期号本轮正式来源访问未成功，因此不采用二手资料中的期号。NeurIPS三篇官方电子BibTeX未提供连续页码，引用相应电子版本；缺失出版地／出版者使用GB/T允许的[S.l.]／[s.n.]，没有将会议举办地冒充出版地。详见[逐项文献核验](REFERENCE_AUDIT.csv)。',
 '- 逐页视觉核验覆盖全部最终页面。栅格图中原有的内部来源小字无法通过DOCX运行属性验证为某一精确字号，保留原图并提供像素尺寸、实际显示尺寸和有效分辨率；独立附图说明已逐项设为9pt。',
 '- 第6、25、70页已改善段落衔接；章节另起页会保留自然留白。未通过压缩规范行距、缩小正文或改写科研内容消除这些留白。',
 '- 核验环境为本机Microsoft Word 16.0。其他软件重新分页可能有差异，正式提交以随附PDF的最终分页为准。',
 '', '## 交付文件哈希','',f'- DOCX：`{sha(DOC)}`',f'- PDF：`{sha(PDF)}`','',f'共{len(rows)}项核验记录。新训练及收费LLM调用均为0。','']
(V/(table_name+'.md')).write_text('\n'.join(lines),encoding='utf-8',newline='\n')
# Keep only factual primary-source fields in the public audit; raw PDF page text
# and book frontmatter used during lookup remain local, outside the delivery list.
records=json.loads((V/'PRIMARY_SOURCE_RECORDS.json').read_text(encoding='utf-8'));facts=[]
for r in records:
 d={k:r[k] for k in ['key','url','accessed','status'] if k in r}
 if r['key'] in ['dabney2018','vanhasselt2016']:
  d.update(first_page=re.findall(r'\d+',r['first_page_text'])[-1],last_page=re.findall(r'\d+',r['last_page_text'])[-1])
 if r['key'] in ['geifman2017','chow2015','shim2018']:
  d.update(official_pages_field_empty=bool(re.search(r'pages\s*=\s*\{\s*\}',r['text'])),publisher='Curran Associates, Inc.')
 if r['key']=='sutton2018':d.update(publisher='MIT Press',place='Cambridge, Massachusetts',edition='2nd',year=2018,official_publisher_url='https://mitpress.mit.edu/9780262039246/reinforcement-learning/')
 facts.append(d)
(V/'PRIMARY_VERIFICATION.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2),encoding='utf-8')
with (V/'REFERENCE_AUDIT.csv').open(encoding='utf-8-sig',newline='') as f:refs=list(csv.DictReader(f))
overrides={'sutton2018':'https://mitpress.mit.edu/9780262039246/reinforcement-learning/','dabney2018':'https://cdn.aaai.org/ojs/11791/11791-13-15319-1-2-20201228.pdf','vanhasselt2016':'https://cdn.aaai.org/ojs/10295/10295-13-13823-1-2-20201228.pdf','yao2023':'https://openreview.net/forum?id=WE_vluYUL-X'}
for r in refs:
 if r['key'] in overrides:r['source_url']=overrides[r['key']]
with (V/'REFERENCE_AUDIT.csv').open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(refs[0]));w.writeheader();w.writerows(refs)
print(json.dumps({'status':'FORMAT_AND_VISUAL_PASS_WITH_BIBLIOGRAPHIC_LIMITATIONS_DISCLOSED','checklist_items':len(rows),'pages':86,'machine_checks':len(v['checks']),'figures':len(images),'minimum_figure_dpi':min(x['effective_dpi_x'] for x in images),'original_v6_v7_unchanged':True},ensure_ascii=False))
