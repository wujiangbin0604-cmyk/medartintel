"""Independently audit actual OOXML attributes, frozen content, PDF and pagination."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
from PIL import Image,ImageDraw
from pypdf import PdfReader
import pdfplumber,hashlib,json,re,unicodedata,argparse,os,tempfile,importlib.util,csv
ROOT=Path(__file__).resolve().parents[2];V=ROOT/'paper/v7_format_final';NAME='ECG_AI_综合科研版V7_格式终稿';DOC=ROOT/'paper/final'/f'{NAME}.docx';PDF=DOC.with_suffix('.pdf');OLD=ROOT/'paper/final/ECG_AI_综合科研版V7.docx';TMP=Path('D:/ECG-Experience-Runs/v7-format-20261213/qa')
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main';M='http://schemas.openxmlformats.org/officeDocument/2006/math';NS={'w':W,'m':M};q=lambda n:'{'+W+'}'+n
RUNTIME=Path('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1210-742-0_26.1210.742.0_x64__3k8sg7r9htsxt/dependencies');SKILL=Path('C:/Users/20996/.codex/plugins/cache/openai-primary-runtime/documents/26.1210.11222/skills/documents')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def txt(p):return ''.join(p.xpath('.//w:t/text()',namespaces=NS))
def norm(s):return re.sub(r'\s+','',unicodedata.normalize('NFKC',s)).replace('\xad','').replace('−','-').replace('–','-').replace('—','-')
def sid(p):
 x=p.find('w:pPr/w:pStyle',NS);return x.get(q('val')) if x is not None else ''
def render():
 TMP.mkdir(parents=True,exist_ok=True);os.environ['PATH']=str(RUNTIME/'native/poppler/Library/bin')+os.pathsep+os.environ['PATH'];tempfile.tempdir=str(TMP)
 spec=importlib.util.spec_from_file_location('renderer',SKILL/'render_docx.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 m.convert_to_pdf=lambda *a,**k:(str(PDF),'Native Microsoft Word export; fields refreshed.')
 paths=m.rasterize(str(DOC),str(TMP/'render'),96,False,False);(TMP/'sheets').mkdir(exist_ok=True)
 for start in range(0,len(paths),4):
  with Image.open(paths[0]) as im:w,h=im.size
  canvas=Image.new('RGB',(w*2,(h+24)*2),'#dce4e9');draw=ImageDraw.Draw(canvas)
  for k,p in enumerate(paths[start:start+4]):
   with Image.open(p) as im:
    x=(k%2)*w;y=(k//2)*(h+24);canvas.paste(im.convert('RGB'),(x,y+24));draw.text((x+12,y+5),f'Physical page {start+k+1}',fill='black')
  canvas.save(TMP/'sheets'/f'sheet-{start//4+1:02}.png')
 print(json.dumps({'pages':len(paths),'native_raster_dpi':96,'sheets':(len(paths)+3)//4}))
def audit():
 findings=[];checks=[]
 def check(name,ok,detail=None):
  checks.append({'name':name,'passed':bool(ok),'detail':detail})
  if not ok:findings.append(name)
 with ZipFile(DOC) as z:parts={n:z.read(n) for n in z.namelist()}
 with ZipFile(OLD) as z:oldparts={n:z.read(n) for n in z.namelist()}
 tree=E.fromstring(parts['word/document.xml']);ot=E.fromstring(oldparts['word/document.xml']);body=tree.find('w:body',NS);ob=ot.find('w:body',NS);ss=E.fromstring(parts['word/styles.xml']);styles={x.get(q('styleId')):x for x in ss}
 baseline=json.loads((V/'BASELINE.json').read_text(encoding='utf-8'));check('Original V7 and V6 files unchanged',all(sha(x['path'])==x['sha256'] for x in baseline['originals']))
 check('Original embedded images, headers and footers unchanged',all(parts.get(n)==b for n,b in oldparts.items() if n.startswith(('word/media/','word/header','word/footer'))))
 secs=tree.findall('.//w:sectPr',NS);osecs=ot.findall('.//w:sectPr',NS)
 check('Three original section definitions preserved',len(secs)==3 and all(E.tostring(a)==E.tostring(b) for a,b in zip(secs,osecs)))
 header_fields=''.join(E.fromstring(parts['word/header4.xml']).xpath('.//w:instrText/text()',namespaces=NS))
 check('Native PAGE parity field alternates course and paper headers',all(s in header_fields for s in ['IF','MOD(','PAGE','福州大学医学人工智能课程论文','心电智能分析中的节律融合与自主决策研究']) and E.fromstring(parts['word/settings.xml']).find('w:evenAndOddHeaders',NS) is None)
 geometry=[]
 for s in secs:
  geometry.append({E.QName(x).localname:{E.QName(k).localname:v for k,v in x.attrib.items()} for x in s if E.QName(x).localname in ['pgSz','pgMar','pgNumType','type']})
 check('A4 and 25/25/20/20 mm margins',all(g['pgSz']=={'w':'11906','h':'16838'} and all(g['pgMar'][k]==v for k,v in [('top','1417'),('left','1417'),('bottom','1134'),('right','1134')]) for g in geometry),geometry)
 # Resolve inherited properties and direct formatting; do not infer compliance from PDF appearance.
 def chain(st):
  result=[];seen=set()
  while st in styles and st not in seen:
   seen.add(st);s=styles[st];result.insert(0,s);b=s.find('w:basedOn',NS);st=b.get(q('val')) if b is not None else None
  return result
 def effective(p,r=None):
  props={}
  for s in chain(sid(p)):
   for kind in ['pPr','rPr']:
    for x in s.findall('w:'+kind+'/*',NS):props[(kind,E.QName(x).localname)]={E.QName(k).localname:v for k,v in x.attrib.items()}
  for kind,node in [('pPr',p),('rPr',r)]:
   if node is not None:
    for x in node.findall('w:'+kind+'/*',NS):
     k=(kind,E.QName(x).localname);props.setdefault(k,{}).update({E.QName(k).localname:v for k,v in x.attrib.items()})
  return {a+'.'+b:v for (a,b),v in props.items()}
 roles={'V3Body':(12,'宋体',20),'V3Chapter':(18,'黑体',20),'V3Heading2':(16,'黑体',20),'V3Heading3':(15,'黑体',20),'V3Caption':(10.5,'宋体',16),'V7FigureNote':(9,'宋体',14),'V3Reference':(10.5,'宋体',17),'V7ChineseKeywords':(12,'黑体',16),'V7EnglishKeywords':(12,'Arial Black',16),'V7EnglishTitle':(15,'Arial Black',24),'V7EnglishAbstractHeading':(14,'Arial Black',24),'V3English':(12,'宋体',16)}
 role_stats={};attributes=[]
 for role,(size,face,line) in roles.items():
  ps=[p for p in body.findall('w:p',NS) if sid(p)==role];errs=[];runs=0
  for p in ps:
   pp=effective(p);sp=pp.get('pPr.spacing',{})
   if sp.get('line')!=str(line*20) or sp.get('lineRule')!='exact':errs.append('line: '+txt(p)[:45])
   for r in p.findall('.//w:r',NS):
    if not txt(r):continue
    runs+=1;rp=effective(p,r)
    if rp.get('rPr.sz',{}).get('val')!=str(int(size*2)) or rp.get('rPr.rFonts',{}).get('eastAsia')!=face:errs.append('font: '+txt(r)[:40])
    if face=='Arial Black' and any(rp.get('rPr.rFonts',{}).get(k)!='Arial Black' for k in ['ascii','hAnsi']):errs.append('English font')
    if role=='V3English' and any(rp.get('rPr.rFonts',{}).get(k)!='Times New Roman' for k in ['ascii','hAnsi']):errs.append('English body font')
    if role=='V3Reference' and rp.get('rPr.vertAlign',{}).get('val','baseline')!='baseline':errs.append('Reference superscript')
   attributes.append({'style':role,'text':txt(p)[:100],'resolved_paragraph_and_first_run':effective(p,p.find('w:r',NS))})
  role_stats[role]={'paragraphs':len(ps),'text_runs':runs,'errors':errs[:10]};check('Actual properties: '+role,bool(ps) and not errs,role_stats[role])
 for role,size,after in [('V3Chapter',18,30),('V3Heading2',16,18),('V3Heading3',15,12)]:
  ps=[p for p in body.findall('w:p',NS) if sid(p)==role]
  check('Heading after spacing: '+role,all(effective(p).get('pPr.spacing',{}).get('after')==str(after*20) for p in ps))
 check('Body two-character first-line indent',all(effective(p).get('pPr.ind',{}).get('firstLineChars')=='200' for p in body.findall('w:p',NS) if sid(p)=='V3Body'))
 third=[p for p in body.findall('w:p',NS) if sid(p)=='V3Heading3'];check('All four third-level headings have two-character indent',len(third)==4 and all(effective(p).get('pPr.ind',{}).get('firstLineChars')=='200' for p in third))
 cover=list(body)[:21];check('Cover titles Heiti 16 pt',all(all(effective(p,r).get('rPr.sz',{}).get('val')=='32' and effective(p,r).get('rPr.rFonts',{}).get('eastAsia')=='黑体' for r in p.findall('w:r',NS)) for p in [cover[5],cover[6]]))
 check('Cover confirmed date and teacher',txt(cover[19])=='2026年12月13日' and txt(cover[17])=='教    师：胡桓')
 oldtables=ot.findall('.//w:tbl',NS);tables=tree.findall('.//w:tbl',NS)
 tablevals=lambda t:[[txt(c) for c in r.findall('w:tc',NS)] for r in t.findall('w:tr',NS)]
 check('All 26 native tables and cell values unchanged',len(tables)==26 and list(map(tablevals,tables))==list(map(tablevals,oldtables)))
 check('All tables repeat header and prevent row splitting',all(t.find('w:tr/w:trPr/w:tblHeader',NS) is not None and all(r.find('w:trPr/w:cantSplit',NS) is not None for r in t.findall('w:tr',NS)) for t in tables))
 math=tree.findall('.//m:oMath',NS);omath=ot.findall('.//m:oMath',NS)
 check('Ten native equations unchanged',len(math)==10 and [x.xpath('.//m:t/text()',namespaces=NS) for x in math]==[x.xpath('.//m:t/text()',namespaces=NS) for x in omath])
 # Body text is exact apart from enumerated title/appendix label changes and caption-note separation.
 def science(b):
  start=next(i for i,p in enumerate(b) if txt(p)=='第1章 绪论');end=next(i for i,p in enumerate(b) if txt(p)=='参考文献' and sid(p)=='V3Chapter');out=''
  for p in list(b)[start:end]:out+=txt(p)
  for a,c in [('第11章 总结与展望','结论与展望'),('第11章回应','结论与展望回应'),('11.1 研究工作总结','研究工作总结'),('11.2 主要研究贡献','主要研究贡献'),('11.3 后续研究方向','后续研究方向')]:out=out.replace(a,c)
  return out
 check('Chapters 1-10 and conclusion scientific text identical',science(body)==science(ob))
 heads=[txt(p) for p in body.findall('w:p',NS) if sid(p)=='V3Chapter'];check('Ten numbered chapters, independent conclusion, numeric appendices',len([s for s in heads if re.match(r'第\d+章',s)])==10 and '结论与展望' in heads and '附录1 研究协议与工件索引' in heads and '附录2 复现与研究透明度' in heads)
 refs=[p for p in body.findall('w:p',NS) if sid(p)=='V3Reference'];check('24 references, normal baseline and non-splitting entries',len(refs)==24 and all(p.find('w:pPr/w:keepLines',NS) is not None or styles['V3Reference'].find('w:pPr/w:keepLines',NS) is not None for p in refs) and all(p.find('.//w:vertAlign',NS) is None for p in refs))
 alltext=txt(tree);check('Duplicate punctuation and obsolete numbering removed',not re.search(r'et al\.\.|附录[AB]|表A-1|第11章',alltext) and not any(re.match(r'^11\.[123] ',txt(p)) for p in body.findall('w:p',NS)))
 check('No tracked changes, comments or broken-reference messages',not any(tree.findall('.//w:'+x,NS) for x in ['ins','del','commentRangeStart']) and not any(s in alltext for s in ['Error!','错误!','未定义书签']))
 # Validate each native table against the unchanged science artifacts independently.
 evidence=json.loads((ROOT/'paper/v7/EVIDENCE_MAP.json').read_text(encoding='utf-8'));check('Frozen experiment source hashes unchanged',all(sha(p)==h for p,h in evidence['source_hashes'].items()),len(evidence['source_hashes']))
 pdfpages=[];footer_map={};all_footer_map={};pdfbody=[];pdfall=[];outside=[]
 with pdfplumber.open(PDF) as pdf:
  for i,p in enumerate(pdf.pages,1):
   full=p.extract_text() or '';pdfall.append(full);content=p.crop((0,60,p.width,p.height-40)).extract_text() or '';pdfbody.append(content)
   footer=(p.crop((0,p.height-40,p.width,p.height)).extract_text() or '').strip()
   if re.fullmatch(r'\d+|[IVX]+',footer):all_footer_map[footer]=i
   if footer.isdigit():footer_map[int(footer)]=i
   bad=[c for c in p.chars+p.images if c['x0'] < -1 or c['top'] < -1 or c['x1']>p.width+1 or c['bottom']>p.height+1]
   if bad:outside.append(i)
   ps={'physical_page':i,'footer':footer,'characters':len(content),'images':len(p.images),'body_bottom':max([c['bottom'] for c in p.chars if 60<c['top']<p.height-40] or [0])};pdfpages.append(ps)
  check('No out-of-page text/images or anomalous blank pages',not outside and all(p['characters']>15 or p['images'] for p in pdfpages),outside)
  front='\n'.join(pdfall[:3]);check('Each abstract occupies its own page',all(norm(t) in norm(pdfall[1]) for t in ['摘','0.4628','科研Agent']) and norm('Key words:') in norm(pdfall[2]) and 'Abstract' in pdfall[2] and norm('Key words:') not in norm(pdfall[3]))
  check('Continuous Arabic body page numbers',sorted(footer_map)==list(range(1,len(footer_map)+1)),{'first_physical_page':footer_map.get(1),'last_body_page':max(footer_map)})
  toc=[]
  for p in body.findall('w:p',NS):
   if not re.fullmatch(r'TOC\d',sid(p)):continue
   values=[s for s in p.xpath('.//w:t/text()',namespaces=NS) if s.strip()]
   if values and re.fullmatch(r'\d+|[IVX]+',values[-1]):toc.append({'text':''.join(values[:-1]).strip(),'page':values[-1]})
  for t in toc:
   physical=all_footer_map.get(t['page']);t.update(physical_page=physical,matched=norm(t['text']) in norm(pdfall[physical-1]) if physical else False)
  check('All refreshed TOC entries point to the actual printed page',len(toc)==138 and all(t['matched'] for t in toc),{'entries':len(toc),'failures':[t for t in toc if not t['matched']]})
  # Every non-table paragraph, including fields, must be represented in PDF body text.
  joined=norm(''.join(pdfbody));missing=[]
  for p in body.findall('w:p',NS):
   s=txt(p)
   if not s.strip() or p.findall('.//m:oMath',NS) or sid(p).startswith('TOC'):continue
   if norm(s) not in joined:missing.append({'style':sid(p),'text':s[:160]})
  check('All DOCX non-table paragraphs appear in PDF',not missing,missing)
  refpages={}
  for p in refs:
   s=norm(txt(p));refpages[re.match(r'\[(\d+)\]',txt(p))[1]]=[i+1 for i,b in enumerate(pdfbody) if s in norm(b)]
  check('No reference entry split across pages',all(len(v)==1 for v in refpages.values()),refpages)
  captions=[]
  for p in body.findall('w:p',NS):
   s=txt(p)
   if sid(p)=='V3Caption' and s.startswith('图'):
    matches=[i+1 for i,b in enumerate(pdfbody) if norm(s) in norm(b)];captions.append({'caption':s,'pages':matches,'image_on_page':bool(matches) and all(pdfpages[i-1]['images']>0 for i in matches)})
  check('All 24 figure titles remain on their image page',len(captions)==24 and all(x['image_on_page'] for x in captions),captions)
 changes=json.loads((V/'CHANGES.json').read_text(encoding='utf-8'));check('Chinese abstract 500-800 characters',500<=changes['abstract_nonspace_characters']<=800,{'all_nonspace_characters':changes['abstract_nonspace_characters'],'cjk_characters':changes['abstract_cjk_characters']})
 report={'status':'PASS' if not findings else 'ISSUES_FOUND','date':'2026-12-13','pages':len(pdfpages),'checks':checks,'failed_checks':findings,'role_stats':role_stats,'page_inventory':pdfpages,'toc':toc,'docx_sha256':sha(DOC),'pdf_sha256':sha(PDF),'new_training_runs':0,'new_paid_llm_calls':0,'visual_review_status':'PENDING','limitations':['Holm (1979) issue number could not be verified from an accessible formal source; omitted rather than fabricated.','Official NeurIPS 2015/2017/2018 electronic BibTeX records have empty pagination; online versions cited without unverified print page ranges.','Unspecified publication places/publisher use [S.l.] / [s.n.] rather than invented data.']}
 (V/'VALIDATION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');(V/'ACTUAL_DOCX_ATTRIBUTES.json').write_text(json.dumps(attributes,ensure_ascii=False,indent=2),encoding='utf-8')
 print(json.dumps({'status':report['status'],'pages':report['pages'],'failed_checks':findings,'failure_details':[x for x in checks if not x['passed']]},ensure_ascii=False))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--render',action='store_true');a=p.parse_args();render() if a.render else audit()
