"""School-specific, format-only patch of the frozen comprehensive V7 package."""
from pathlib import Path
from zipfile import ZipFile
from copy import deepcopy
from lxml import etree as E
import hashlib,json,re,csv,argparse,posixpath
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'paper/v7_format_final';OUT.mkdir(exist_ok=True)
NAME='ECG_AI_综合科研版V7_格式终稿';SRC=ROOT/'paper/final/ECG_AI_综合科研版V7.docx';DOC=ROOT/'paper/final'/f'{NAME}.docx'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main';R='http://schemas.openxmlformats.org/officeDocument/2006/relationships';NS={'w':W,'r':R};q=lambda n:'{'+W+'}'+n
DATE='2026-12-13'
CN='''本文针对跨患者心电分析的节律互补、预测可靠性、证据成本与策略经验问题，构建波形—RR融合、选择性分类、预算约束决策及LLM–RL科研Agent框架。历史固定划分与37个开发患者组、86,286拍的交叉拟合研究分别评价；模型结合七项历史RR特征及有效性掩码，使用独立患者确定拒识阈值。序贯环境约束工具成本与动作合法性，比较固定分类、规则、贪心、监督效用及多种强化学习策略；统计推断先在患者内平均种子。

60次节律训练中，融合模型合并OOF的Macro-F1均值±种子样本标准差为0.4628±0.0230，高于波形CNN的0.3584±0.0259和打乱RR的0.3530±0.0147，但S类召回下降、F类识别仍弱。拒识后覆盖率0.8795、接受错误率0.1611，全部F支持上的保留召回仅0.0047。五外层、三内层、五RL种子形成310行正式评价。NSVF患者等权效用中，DQN较贪心提高0.449（95%置信区间0.247–0.644，Holm校正p=0.0074）；较融合差值−0.148（−0.332–0.061），未达统计显著。监督效用对照较强，CVaR覆盖率极低。策略知识稳定性为0/5种子、0/5外层通过；20项独立提取产生10条候选、0条验证通过，未满足跨至少三个源种子的功能重复判据。

四个固定心拍的48项协同任务中，六组均完成8/8要求，共224次请求；Hybrid减少语言请求但增加工具成本。结构化任务、动作约束与事实注册支持证据追溯，任务完成、分类正确及资源消耗分别评价。研究支持节律互补及特定条件下的自主决策价值；稳定知识与有效复用尚缺独立证据，有限外部患者及回顾性专家定位心拍不能确立前瞻性临床有效性。同时保留类别不均衡、稀有类别支持不足及外部来源有限等边界，不将任务成功等同于分类正确或临床有效，也不将种子标准差解释为独立患者置信区间。'''
CNKEY='关键词：心电分析，节律融合，选择性分类，强化学习，科研Agent'
ENKEY='Key words: ECG analysis, rhythm-aware learning, selective classification, reinforcement learning, research agent'
# Verified journal fields come from the frozen publisher-deposited Crossref records.
# Electronic proceedings with empty official page fields are cited as C/OL, without guessed print pagination.
REFS=[
"MOODY G B, MARK R G. The impact of the MIT-BIH Arrhythmia Database[J]. IEEE Engineering in Medicine and Biology Magazine, 2001, 20(3): 45-50. DOI: 10.1109/51.932724.",
"DE CHAZAL P, O'DWYER M, REILLY R B. Automatic classification of heartbeats using ECG morphology and heartbeat interval features[J]. IEEE Transactions on Biomedical Engineering, 2004, 51(7): 1196-1206. DOI: 10.1109/TBME.2004.827359.",
"KIRANYAZ S, INCE T, GABBOUJ M. Real-time patient-specific ECG classification by 1-D convolutional neural networks[J]. IEEE Transactions on Biomedical Engineering, 2016, 63(3): 664-675. DOI: 10.1109/TBME.2015.2468589.",
"SUTTON R S, BARTO A G. Reinforcement learning: an introduction[M]. 2nd ed. Cambridge, MA: MIT Press, 2018.",
"MNIH V, KAVUKCUOGLU K, SILVER D, et al. Human-level control through deep reinforcement learning[J]. Nature, 2015, 518(7540): 529-533. DOI: 10.1038/nature14236.",
"VAN HASSELT H, GUEZ A, SILVER D. Deep reinforcement learning with double Q-learning[C]//Proceedings of the Thirtieth AAAI Conference on Artificial Intelligence. [S.l.]: AAAI Press, 2016: 2094-2100. DOI: 10.1609/aaai.v30i1.10295.",
"DABNEY W, ROWLAND M, BELLEMARE M G, et al. Distributional reinforcement learning with quantile regression[C]//Proceedings of the Thirty-Second AAAI Conference on Artificial Intelligence. [S.l.]: AAAI Press, 2018: 2892-2901. DOI: 10.1609/aaai.v32i1.11791.",
"YAO S, ZHAO J, YU D, et al. ReAct: synergizing reasoning and acting in language models[C/OL]//International Conference on Learning Representations. [S.l.: s.n.], 2023[2026-12-13]. https://openreview.net/forum?id=WE_vluYUL-X.",
"GUO C, PLEISS G, SUN Y, et al. On calibration of modern neural networks[C/OL]//Proceedings of the 34th International Conference on Machine Learning: Vol. 70. [S.l.]: PMLR, 2017: 1321-1330[2026-12-13]. https://proceedings.mlr.press/v70/guo17a.html.",
"EL-YANIV R, WIENER Y. On the foundations of noise-free selective classification[J]. Journal of Machine Learning Research, 2010, 11(53): 1605-1641.",
"GEIFMAN Y, EL-YANIV R. Selective classification for deep neural networks[C/OL]//Advances in Neural Information Processing Systems: Vol. 30. Red Hook, NY: Curran Associates, 2017[2026-12-13]. https://proceedings.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html.",
"BELLEMARE M G, DABNEY W, MUNOS R. A distributional perspective on reinforcement learning[C/OL]//Proceedings of the 34th International Conference on Machine Learning: Vol. 70. [S.l.]: PMLR, 2017: 449-458[2026-12-13]. https://proceedings.mlr.press/v70/bellemare17a.html.",
"CHOW Y, TAMAR A, MANNOR S, et al. Risk-sensitive and robust decision-making: a CVaR optimization approach[C/OL]//Advances in Neural Information Processing Systems: Vol. 28. Red Hook, NY: Curran Associates, 2015[2026-12-13]. https://proceedings.neurips.cc/paper/2015/hash/64223ccf70bbb65a3a4aceac37e21016-Abstract.html.",
"GOLDBERGER A L, AMARAL L A N, GLASS L, et al. PhysioBank, PhysioToolkit, and PhysioNet: components of a new research resource for complex physiologic signals[J]. Circulation, 2000, 101(23): e215-e220. DOI: 10.1161/01.CIR.101.23.e215.",
"YAKUSHENKO E. St Petersburg INCART 12-lead Arrhythmia Database: version 1.0.0[DB/OL]. PhysioNet, 2008-05-01[2026-12-13]. https://physionet.org/content/incartdb/1.0.0/. DOI: 10.13026/C2V88N.",
"MONDÉJAR-GUERRA V, NOVO J, ROUCO J, et al. Heartbeat classification fusing temporal and morphological information of ECGs via ensemble of classifiers[J]. Biomedical Signal Processing and Control, 2019, 47: 41-48. DOI: 10.1016/j.bspc.2018.08.007.",
"SHIM H, HWANG S J, YANG E. Joint active feature acquisition and classification with variable-size set encoding[C/OL]//Advances in Neural Information Processing Systems: Vol. 31. Red Hook, NY: Curran Associates, 2018[2026-12-13]. https://proceedings.neurips.cc/paper/2018/hash/e5841df2166dd424a57127423d276bbe-Abstract.html.",
"HOLM S. A simple sequentially rejective multiple test procedure[J]. Scandinavian Journal of Statistics, 1979, 6: 65-70.",
"HEWITT J, LIANG P. Designing and interpreting probes with control tasks[C]//Proceedings of the 2019 Conference on Empirical Methods in Natural Language Processing and the 9th International Joint Conference on Natural Language Processing (EMNLP-IJCNLP). Hong Kong, China: Association for Computational Linguistics, 2019: 2733-2743. DOI: 10.18653/v1/D19-1275.",
"KORNBLITH S, NOROUZI M, LEE H, et al. Similarity of neural network representations revisited[C/OL]//Proceedings of the 36th International Conference on Machine Learning: Vol. 97. [S.l.]: PMLR, 2019: 3519-3529[2026-12-13]. https://proceedings.mlr.press/v97/kornblith19a.html.",
"PAN S J, YANG Q. A survey on transfer learning[J]. IEEE Transactions on Knowledge and Data Engineering, 2010, 22(10): 1345-1359. DOI: 10.1109/TKDE.2009.191.",
"SCHICK T, DWIVEDI-YU J, DESSI R, et al. Toolformer: language models can teach themselves to use tools[C/OL]//Advances in Neural Information Processing Systems: Vol. 36. San Diego, CA: Neural Information Processing Systems Foundation, 2023: 68539-68551[2026-12-13]. https://proceedings.neurips.cc/paper_files/paper/2023/hash/d842425e4bf79ba039352da0f658a906-Abstract-Conference.html. DOI: 10.52202/075280-2997.",
"VAN CALSTER B, MCLERNON D J, VAN SMEDEN M, et al. Calibration: the Achilles heel of predictive analytics[J]. BMC Medicine, 2019, 17(1): 230. DOI: 10.1186/s12916-019-1466-7.",
"COLLINS G S, MOONS K G M, DHIMAN P, et al. TRIPOD+AI statement: updated guidance for reporting clinical prediction models that use regression or machine learning methods[J]. BMJ, 2024, 385: e078378. DOI: 10.1136/bmj-2023-078378.",
]
KEYS=['moody2001','dechazal2004','kiranyaz2016','sutton2018','mnih2015','vanhasselt2016','dabney2018','yao2023','guo2017','elyaniv2010','geifman2017','bellemare2017','chow2015','goldberger2000','incart','mondejar2019','shim2018','holm1979','hewitt2019','kornblith2019','pan2010','schick2023','vancalster2019','collins2024']
REPLACE={'第11章 总结与展望':'结论与展望','第11章回应':'结论与展望回应','11.1 研究工作总结':'研究工作总结','11.2 主要研究贡献':'主要研究贡献','11.3 后续研究方向':'后续研究方向','附录A':'附录1','附录B':'附录2','表A-1':'表附1-1'}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def text(p):return ''.join(p.xpath('.//w:t/text()',namespaces=NS))
def child(p,n):
 x=p.find('w:'+n,NS)
 if x is None:x=E.SubElement(p,q(n))
 return x
def font(rpr,size,face='宋体',latin='Times New Roman'):
 f=child(rpr,'rFonts')
 for a in ['asciiTheme','hAnsiTheme','eastAsiaTheme','cstheme']:f.attrib.pop(q(a),None)
 for k,v in [('eastAsia',face),('ascii',latin),('hAnsi',latin),('cs',latin)]:f.set(q(k),v)
 for k in ['sz','szCs']:child(rpr,k).set(q('val'),str(round(size*2)))
def fmtpara(p,size,face='宋体',latin='Times New Roman',line=None,after=None,first=None,baseline=False):
 pp=child(p,'pPr')
 if line is not None:
  sp=child(pp,'spacing');sp.set(q('line'),str(round(line*20)));sp.set(q('lineRule'),'exact')
 if after is not None:child(pp,'spacing').set(q('after'),str(round(after*20)))
 if first is not None:
  ind=child(pp,'ind');ind.set(q('firstLine'),str(round(first*size*20)));ind.set(q('firstLineChars'),str(first*100))
 for r in p.findall('.//w:r',NS):
  rp=child(r,'rPr');font(rp,size,face,latin)
  if baseline:
   for a in list(rp):
    if E.QName(a).localname in ['vertAlign','position']:rp.remove(a)
def settext(p,s):
 runs=p.findall('w:r',NS);rp=deepcopy(runs[0].find('w:rPr',NS)) if runs and runs[0].find('w:rPr',NS) is not None else None
 for x in list(p):
  if x.tag not in [q('pPr'),q('bookmarkStart'),q('bookmarkEnd')]:p.remove(x)
 r=E.SubElement(p,q('r'))
 if rp is not None:r.append(rp)
 t=E.SubElement(r,q('t'));t.text=s;t.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
def styleid(p):
 x=p.find('w:pPr/w:pStyle',NS);return x.get(q('val')) if x is not None else ''
def setstyle(p,n):child(child(p,'pPr'),'pStyle').set(q('val'),n)
def alternating_headers(parts):
 # The inherited V6 header already contains IF MOD(PAGE,2). Enabling the global
 # duplex setting additionally inserts parity blank pages at restarted sections.
 # Preserve the original native conditional-header implementation and settings.
 with ZipFile(SRC) as z:parts['word/settings.xml']=z.read('word/settings.xml')
def build():
 originals=[SRC,SRC.with_suffix('.pdf'),ROOT/'paper/draft/ECG_AI_综合科研版V7.md',ROOT/'paper/final/ECG_AI_课程论文_完整研究版V6.docx',ROOT/'paper/final/ECG_AI_课程论文_完整研究版V6.pdf',ROOT/'paper/draft/ECG_AI_课程论文_完整研究版V6.md']
 baseline={'created':DATE,'school_source':'https://xjzz.fzu.edu.cn/info/1083/3979.htm','originals':[{'path':str(p),'sha256':sha(p),'bytes':p.stat().st_size} for p in originals]}
 with ZipFile(SRC) as z:parts={n:z.read(n) for n in z.namelist()};infos=z.infolist()
 tree=E.fromstring(parts['word/document.xml']);body=tree.find('w:body',NS);styles=E.fromstring(parts['word/styles.xml'])
 baseline['styles_xml_sha256']=hashlib.sha256(parts['word/styles.xml']).hexdigest()
 (OUT/'BASELINE.json').write_text(json.dumps(baseline,ensure_ascii=False,indent=2),encoding='utf-8')
 lookup={s.get(q('styleId')):s for s in styles}
 roles=[('V7ChineseKeywords',12,'黑体','Times New Roman',16),('V7EnglishKeywords',12,'Arial Black','Arial Black',16),('V7EnglishTitle',15,'Arial Black','Arial Black',24),('V7EnglishAbstractHeading',14,'Arial Black','Arial Black',24),('V7FigureNote',9,'宋体','Times New Roman',14)]
 for name,size,face,latin,line in roles:
  base='V3Caption' if name=='V7FigureNote' else 'V3AbstractHeading' if name=='V7EnglishAbstractHeading' else 'V3Subtitle' if name=='V7EnglishTitle' else 'V3English'
  s=deepcopy(lookup[base]);s.set(q('styleId'),name);child(s,'name').set(q('val'),name);font(child(s,'rPr'),size,face,latin)
  pp=child(s,'pPr');sp=child(pp,'spacing');sp.set(q('line'),str(line*20));sp.set(q('lineRule'),'exact')
  if name in ['V7ChineseKeywords','V7EnglishKeywords','V7FigureNote']:
   child(pp,'jc').set(q('val'),'left');child(pp,'ind').set(q('firstLine'),'0')
  if name=='V7FigureNote':sp.set(q('before'),'0');sp.set(q('after'),'120');child(pp,'keepLines')
  styles.append(s);lookup[name]=s
 for name,size,face,line,after in [('V3Body',12,'宋体',20,None),('V3Chapter',18,'黑体',20,30),('V3Heading2',16,'黑体',20,18),('V3Heading3',15,'黑体',20,12),('V3Reference',10.5,'宋体',17,None),('V3Caption',10.5,'宋体',16,6),('V3English',12,'宋体',16,None)]:
  s=lookup[name];font(child(s,'rPr'),size,face)
  sp=child(child(s,'pPr'),'spacing');sp.set(q('line'),str(line*20));sp.set(q('lineRule'),'exact')
  if after is not None:sp.set(q('after'),str(after*20))
  if name=='V3Heading3':ind=child(child(s,'pPr'),'ind');ind.set(q('firstLine'),'600');ind.set(q('firstLineChars'),'200')
 # Apply intended typography to actual runs as well as named styles.
 before=[];changes=[];figurenotes=0
 for i,p in enumerate(list(body)):
  if p.tag!=q('p'):continue
  old=text(p);sid=styleid(p);before.append({'index':i,'style':sid,'text':old})
  if i in [5,6]:fmtpara(p,16,'黑体','黑体')
  if i==19:settext(p,'2026年12月13日')
  if i in [24,25,26]:settext(p,CN.split('\n\n')[i-24])
  if i==27:settext(p,CNKEY);setstyle(p,'V7ChineseKeywords');fmtpara(p,12,'黑体','黑体',line=16,first=0)
  if i in [29,30]:setstyle(p,'V7EnglishTitle');fmtpara(p,15,'Arial Black','Arial Black',24)
  if i==31:setstyle(p,'V7EnglishAbstractHeading');fmtpara(p,14,'Arial Black','Arial Black',24)
  if i==35:settext(p,ENKEY);setstyle(p,'V7EnglishKeywords');fmtpara(p,12,'Arial Black','Arial Black',16,first=0)
  if sid in ['V3Chapter','V3Heading2','V3Heading3','V3Body','V3Reference','V3Caption'] and i not in [27]:
   size,face,line={'V3Chapter':(18,'黑体',20),'V3Heading2':(16,'黑体',20),'V3Heading3':(15,'黑体',20),'V3Body':(12,'宋体',20),'V3Reference':(10.5,'宋体',17),'V3Caption':(10.5,'宋体',16)}[sid]
   fmtpara(p,size,face,line=line,first=2 if sid in ['V3Body','V3Heading3'] else None,baseline=sid=='V3Reference')
  new=text(p)
  for a,b in REPLACE.items():new=new.replace(a,b)
  if new!=text(p):
   # Only headings and appendix prose contain these tokens; preserve other body structures.
   settext(p,new)
  if sid=='V3Reference':
   n=int(re.match(r'\[(\d+)\]',old)[1]);settext(p,f'[{n}] '+REFS[n-1]);fmtpara(p,10.5,baseline=True,line=17);child(child(p,'pPr'),'keepLines');child(child(p,'pPr'),'jc').set(q('val'),'left')
  if sid=='V3Caption' and old.startswith('图') and '。' in text(p):
   title,note=text(p).split('。',1)
   if note:
    settext(p,title+'。');fmtpara(p,10.5,line=16,after=0);child(child(p,'pPr'),'keepNext');child(child(p,'pPr'),'keepLines')
    np=E.Element(q('p'));setstyle(np,'V7FigureNote');settext(np,note);fmtpara(np,9,line=14,first=0);child(child(np,'pPr'),'keepLines');body.insert(list(body).index(p)+1,np);figurenotes+=1
  if old!=text(p):changes.append({'index':i,'before':old,'after':text(p)})
 # Keep every figure with its title and note, while allowing body paragraphs to flow.
 for p in body.findall('w:p',NS):
  if p.findall('.//w:drawing',NS):child(child(p,'pPr'),'keepNext');child(child(p,'pPr'),'keepLines')
  if styleid(p).startswith('V3Heading') or styleid(p)=='V3Chapter':child(child(p,'pPr'),'keepNext')
 # Balance short chapter endings by moving intact explanatory paragraphs, without
 # altering fonts, line spacing, figures, results or the chapter-start rule.
 paragraphs=body.findall('w:p',NS)
 for j,p in enumerate(paragraphs):
  if text(p)=='1.8 论文结构':child(child(paragraphs[j+1],'pPr'),'keepLines')
  if text(p) in ['4.10 本章小结','9.12 本章小结']:
   assert styleid(paragraphs[j-1])=='V3Body'
   child(child(paragraphs[j-1],'pPr'),'keepNext');child(child(paragraphs[j-1],'pPr'),'keepLines')
 for instr in tree.findall('.//w:instrText',NS):
  if 'TOC ' in (instr.text or ''):instr.text=instr.text.replace('V3AbstractHeading,1,','V3AbstractHeading,1,V7EnglishAbstractHeading,1,')
 parts['word/document.xml']=E.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True);parts['word/styles.xml']=E.tostring(styles,encoding='UTF-8',xml_declaration=True,standalone=True)
 alternating_headers(parts)
 with ZipFile(DOC,'w') as z:
  for item in infos:z.writestr(item,parts[item.filename])
 md=(ROOT/'paper/draft/ECG_AI_综合科研版V7.md').read_text(encoding='utf-8')
 md=re.sub(r'(## 摘要\n\n).*?(\n\n关键词：[^\n]+)',lambda m:m[1]+CN+'\n\n'+CNKEY,md,count=1,flags=re.S)
 md=re.sub(r'^Key words:.*$',ENKEY,md,flags=re.M)
 for a,b in REPLACE.items():md=md.replace(a,b)
 for i,r in enumerate(REFS,1):md=re.sub(r'^\['+str(i)+r'\] .+$',lambda m:f'[{i}] '+r,md,flags=re.M)
 (ROOT/'paper/draft'/f'{NAME}.md').write_text(md,encoding='utf-8',newline='\n')
 report={'date':DATE,'cover_date':'2026年12月13日','teacher':'胡桓','changed_paragraphs':changes,'figure_notes_split':figurenotes,'short_page_flow_adjustments':['1.8 heading and first paragraph kept together intact','Last 4.9 paragraph kept with 4.10 summary','Last 9.11 paragraph kept with 9.12 summary'],'abstract_nonspace_characters':len(re.sub(r'\s','',CN)),'abstract_cjk_characters':len(re.findall('[\u4e00-\u9fff]',CN)),'original_duplicate_et_al':sum(x['text'].count('et al..') for x in before),'new_training_runs':0,'new_paid_llm_calls':0}
 (OUT/'CHANGES.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
 refrows=[]
 for i,(key,ref) in enumerate(zip(KEYS,REFS),1):
  mp=ROOT/'paper/v7/reference_metadata'/f'{key}.json'
  m=json.loads(mp.read_text(encoding='utf-8')) if mp.exists() else {'url':'https://www.jstor.org/stable/4615733'}
  note='正式来源已核验；未新增文献'
  if key in ['geifman2017','chow2015','shim2018']:note='官方BibTeX页码字段为空；引用电子会议版本，未采纳二手连续页码；出版地由出版商官网核验'
  if key=='holm1979':note='作者、题名、年卷页已核验；正式来源期号本轮未能读取，未采用二手资料中的6(2)，保留6:65-70'
  if '[S.l.' in ref:note+='；出版地未在正式记录中明确，按GB/T使用[S.l.]，未以会议举办地代替出版地'
  if key=='yao2023':note+='；电子ICLR论文无连续页码，出版者未明确，使用[s.n.]'
  if key=='incart':note+='；版本DOI由PhysioNet页面明确提供，已补10.13026/C2V88N'
  refrows.append({'number':i,'key':key,'source_url':m.get('url',''),'access_date':DATE,'final_reference':ref,'verification_notes':note})
 with (OUT/'REFERENCE_AUDIT.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(refrows[0]));w.writeheader();w.writerows(refrows)
 print(json.dumps({k:v for k,v in report.items() if k!='changed_paragraphs'},ensure_ascii=False))
def merge(updated):
 with ZipFile(DOC) as z:base={n:z.read(n) for n in z.namelist()};infos=z.infolist()
 with ZipFile(updated) as z:word={n:z.read(n) for n in z.namelist()}
 old=E.fromstring(base['word/document.xml']);new=E.fromstring(word['word/document.xml']);ob=old.find('w:body',NS);nb=new.find('w:body',NS)
 secs=old.findall('.//w:sectPr',NS);assert len(secs)==len(new.findall('.//w:sectPr',NS))==3
 for a,b in zip(new.findall('.//w:sectPr',NS),secs):a.getparent().replace(a,deepcopy(b))
 def end(b):return next(i for i,x in enumerate(b) if x.find('w:pPr/w:sectPr',NS) is not None)
 oe,ne=end(ob),end(nb)
 for x in list(nb)[:ne+1]:nb.remove(x)
 for i,x in enumerate(list(ob)[:oe+1]):nb.insert(i,deepcopy(x))
 def imgs(parts):
  rs=E.fromstring(parts['word/_rels/document.xml.rels']);return {r.get('Id'):hashlib.sha256(parts[posixpath.normpath('word/'+r.get('Target'))]).hexdigest() for r in rs if r.get('Type','').endswith('/image')}
 a,b=imgs(base),imgs(word);byhash={v:k for k,v in a.items()}
 for x in nb.iter():
  for attr,value in list(x.attrib.items()):
   if attr.startswith('{'+R+'}') and value in b:assert b[value] in byhash;x.set(attr,byhash[b[value]])
 known={s.get(q('styleId')) for s in E.fromstring(base['word/styles.xml'])};used={x.get(q('val')) for x in new.findall('.//w:pStyle',NS)+new.findall('.//w:rStyle',NS)};assert used<=known,used-known
 base['word/document.xml']=E.tostring(new,encoding='UTF-8',xml_declaration=True,standalone=True)
 with ZipFile(DOC,'w') as z:
  for item in infos:z.writestr(item,base[item.filename])
 print('Updated native Word field caches; preserved style, media, footer, cover and section package.')
def polish():
 with ZipFile(DOC) as z:parts={n:z.read(n) for n in z.namelist()};infos=z.infolist()
 tree=E.fromstring(parts['word/document.xml']);body=tree.find('w:body',NS);styles=E.fromstring(parts['word/styles.xml'])
 for p in body.findall('w:p',NS):
  if sid:=styleid(p):
   if sid=='V3Reference':child(child(p,'pPr'),'jc').set(q('val'),'left')
   if sid=='V7ChineseKeywords':fmtpara(p,12,'黑体','黑体',line=16,first=0)
 for i in [5,6]:fmtpara(list(body)[i],16,'黑体','黑体')
 for s in styles:
  if s.get(q('styleId'))=='V3Reference':child(child(s,'pPr'),'jc').set(q('val'),'left')
  if s.get(q('styleId'))=='V7ChineseKeywords':font(child(s,'rPr'),12,'黑体','黑体')
 parts['word/document.xml']=E.tostring(tree,encoding='UTF-8',xml_declaration=True,standalone=True);parts['word/styles.xml']=E.tostring(styles,encoding='UTF-8',xml_declaration=True,standalone=True)
 alternating_headers(parts)
 with ZipFile(DOC,'w') as z:
  for item in infos:z.writestr(item,parts[item.filename])
 print('Reference paragraphs aligned left; cover titles and Chinese keywords use Heiti for all characters.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--merge',type=Path);p.add_argument('--polish',action='store_true');a=p.parse_args();polish() if a.polish else merge(a.merge) if a.merge else build()
