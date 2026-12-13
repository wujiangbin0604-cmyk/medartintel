"""Build V7 by patching the frozen V6 package; retain its actual style system."""
from pathlib import Path
from zipfile import ZipFile
from copy import deepcopy
from lxml import etree as E
from PIL import Image
import re,json,hashlib,math

ROOT=Path(__file__).resolve().parents[2]
DATA=Path('D:/ECG-Experience-Runs/github_main_f7e38a9_20261210')
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
M='http://schemas.openxmlformats.org/officeDocument/2006/math'
NS={'w':W,'r':R,'m':M,'wp':'http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing','a':'http://schemas.openxmlformats.org/drawingml/2006/main','pic':'http://schemas.openxmlformats.org/drawingml/2006/picture'}
REF=ROOT/'paper/final/ECG_AI_课程论文_完整研究版V6.docx'
NAME='ECG_AI_综合科研版V7'
MD=ROOT/'paper/draft'/f'{NAME}.md'
OUT=ROOT/'paper/final'/f'{NAME}.docx'
TITLE='心电智能分析中的节律融合与自主决策研究'
SUBTITLE='基于强化学习与大语言模型的科研Agent'
EN_TITLE='Intelligent ECG Analysis with Rhythm-Aware Learning and Autonomous Decision-Making'
EN_SUBTITLE='A Research Agent Integrating Reinforcement Learning and Large Language Models'

def q(n):return '{'+W+'}'+n
def xml(b):return E.fromstring(b)
def dump(x):return E.tostring(x,encoding='UTF-8',xml_declaration=True,standalone=True)
def text(p):return ''.join(p.xpath('.//w:t/text()',namespaces=NS))
def sha(b):return hashlib.sha256(b).hexdigest()

def build():
    baseline=json.loads((ROOT/'paper/v7/TEMPLATE_BASELINE.json').read_text(encoding='utf-8'))
    assert sha(REF.read_bytes())==baseline['v6_files'][0]['sha256']
    with ZipFile(REF) as z:parts={n:z.read(n) for n in z.namelist()}
    doc=xml(parts['word/document.xml']);body=doc.find('w:body',NS)
    rel=xml(parts['word/_rels/document.xml.rels']);cts=xml(parts['[Content_Types].xml'])
    paras=body.findall('w:p',NS)
    templates={}
    for p in doc.findall('.//w:p',NS):
        st=p.find('w:pPr/w:pStyle',NS)
        if st is not None:
            name=st.get(q('val'))
            if name not in templates:templates[name]=deepcopy(p)
    assert all(k in templates for k in ['V3Body','V3Chapter','V3Heading2','V3Heading3','V3English','V3Reference','V3Caption','V3Table','V3Equation'])
    # A plain body text run is the source of all ordinary inline typography.
    body_runs=[r.find('w:rPr',NS) for r in templates['V3Body'].findall('w:r',NS) if r.find('w:t',NS) is not None and r.find('w:rPr',NS) is not None]
    body_rpr=deepcopy(body_runs[0]) if body_runs else E.Element(q('rPr'))
    cover_end=next(i for i,x in enumerate(body) if x.find('w:pPr/w:sectPr',NS) is not None)
    cover=deepcopy(list(body)[:cover_end+1])
    section_paras=[deepcopy(p) for p in paras if p.find('w:pPr/w:sectPr',NS) is not None]
    front_end=section_paras[1];final_sect=deepcopy(body.find('w:sectPr',NS))
    table_template=deepcopy(body.find('w:tbl',NS))
    figure_template=deepcopy(next(p for p in paras if p.find('.//w:drawing',NS) is not None and p.xpath('./w:pPr/w:pStyle[@w:val="V3Figure"]',namespaces=NS)))
    for x in list(body):body.remove(x)
    for p in cover:body.append(p)
    # Only existing title slots change; school artwork and author/course fields remain.
    for p,value in [(cover[5], '题    目：'+TITLE),(cover[6],SUBTITLE)]:
        ts=p.findall('.//w:t',NS)
        assert ts
        ts[0].text=value
        for t in ts[1:]:t.text=''
    def pbase(style):
        p=deepcopy(templates.get(style,templates['V3Body']))
        for child in list(p):
            if child.tag!=q('pPr'):p.remove(child)
        return p
    def inline(p,value,style='V3Body'):
        original=templates.get(style,templates['V3Body'])
        rpr=deepcopy(body_rpr)
        if style!='V3Body':
            suitable=[r for r in original.findall('w:r',NS) if r.find('w:t',NS) is not None and r.find('w:rPr',NS) is not None]
            if suitable:rpr=deepcopy(suitable[0].find('w:rPr',NS))
        # Strip reference superscript inherited from a citation-bearing first run.
        for x in list(rpr):
            if x.tag in [q('vertAlign'),q('highlight')] or (style=='V3Table' and x.tag in [q('b'),q('bCs')]):rpr.remove(x)
        value=value.replace('**','').replace('`','')
        for token in re.split(r'(\[\d+(?:[,，\-]\d+)*\])',value):
            if not token:continue
            r=E.SubElement(p,q('r'));r.append(deepcopy(rpr))
            if re.fullmatch(r'\[\d+(?:[,，\-]\d+)*\]',token):E.SubElement(r.find('w:rPr',NS),q('vertAlign')).set(q('val'),'superscript')
            t=E.SubElement(r,q('t'));t.set('{http://www.w3.org/XML/1998/namespace}space','preserve');t.text=token
    def paragraph(value,style='V3Body',pagebreak=False):
        p=pbase(style);inline(p,value,style)
        if pagebreak:
            prop=p.find('w:pPr',NS)
            if prop is None:prop=E.SubElement(p,q('pPr'))
            if prop.find('w:pageBreakBefore',NS) is None:E.SubElement(prop,q('pageBreakBefore'))
        body.append(p);return p
    def pagebreak():
        p=E.SubElement(body,q('p'));r=E.SubElement(p,q('r'));E.SubElement(r,q('br')).set(q('type'),'page')
    def heading(value,style,anchor):
        p=paragraph(value,style,style=='V3Chapter')
        start=E.Element(q('bookmarkStart'));start.set(q('id'),str(anchor));start.set(q('name'),'V7_'+str(anchor));p.insert(1,start)
        end=E.SubElement(p,q('bookmarkEnd'));end.set(q('id'),str(anchor))
    relationships={x.get('Id') for x in rel};rid=5000;figcount=0;images=[];tables=[];equations=[];anchor=20000
    def figure(caption,src):
        nonlocal rid,figcount
        path=(MD.parent/src).resolve()
        if not path.exists():
            for base in [DATA,ROOT]:
                candidate=base/src.replace('../../','')
                if candidate.exists():path=candidate;break
        assert path.is_file(),src
        data=path.read_bytes();suffix=path.suffix.lower().lstrip('.')
        assert suffix in ('png','jpg','jpeg')
        figcount+=1;name=f'v7_{figcount:03}_{sha(data)[:10]}.{suffix}'
        parts['word/media/'+name]=data
        while 'rId'+str(rid) in relationships:rid+=1
        newrid='rId'+str(rid);relationships.add(newrid);rid+=1
        E.SubElement(rel,'{http://schemas.openxmlformats.org/package/2006/relationships}Relationship',Id=newrid,Type=R+'/image',Target='media/'+name)
        if not any(x.get('Extension')==suffix for x in cts):E.SubElement(cts,'{http://schemas.openxmlformats.org/package/2006/content-types}Default',Extension=suffix,ContentType='image/png' if suffix=='png' else 'image/jpeg')
        p=deepcopy(figure_template)
        for x in list(p):
            if x.tag==q('bookmarkStart') or x.tag==q('bookmarkEnd'):p.remove(x)
        p.find('.//a:blip',NS).set('{'+R+'}embed',newrid)
        width,height=Image.open(path).size
        cx=int(min(6.35,4.6*width/height)*914400);cy=int(cx*height/width)
        for x in p.findall('.//wp:extent',NS)+p.findall('.//a:xfrm/a:ext',NS):x.set('cx',str(cx));x.set('cy',str(cy))
        for x in p.findall('.//wp:docPr',NS):x.set('id',str(10000+figcount));x.set('name','V7 Figure '+str(figcount));x.set('descr',caption)
        body.append(p);paragraph(caption,'V3Caption')
        images.append({'caption':caption,'source':str(path),'sha256':sha(data),'package_part':'word/media/'+name})
    def table(rows):
        n=len(rows[0]);assert n<=6 and all(len(r)==n for r in rows)
        t=deepcopy(table_template)
        for row in t.findall('w:tr',NS):t.remove(row)
        grid=t.find('w:tblGrid',NS)
        for x in list(grid):grid.remove(x)
        weights=[1]*n
        if 3<=n<6:weights[0]=1.3
        widths=[int(9144*w/sum(weights)) for w in weights]
        for width in widths:E.SubElement(grid,q('gridCol')).set(q('w'),str(width))
        for i,row in enumerate(rows):
            tr=E.SubElement(t,q('tr'));pr=E.SubElement(tr,q('trPr'));E.SubElement(pr,q('cantSplit'))
            if i==0:E.SubElement(pr,q('tblHeader'))
            for value,width in zip(row,widths):
                tc=E.SubElement(tr,q('tc'));prop=E.SubElement(tc,q('tcPr'));v=E.SubElement(prop,q('tcW'));v.set(q('w'),str(width));v.set(q('type'),'dxa')
                E.SubElement(prop,q('vAlign')).set(q('val'),'center')
                margins=E.SubElement(prop,q('tcMar'))
                for side in ['left','right']:
                    margin=E.SubElement(margins,q(side));margin.set(q('w'),'40');margin.set(q('type'),'dxa')
                pp=pbase('V3Table');inline(pp,value,'V3Table');tc.append(pp)
                if i==0:
                    for r in pp.findall('w:r',NS):E.SubElement(r.find('w:rPr',NS),q('b'))
                    sh=E.SubElement(prop,q('shd'));sh.set(q('fill'),'F2F2F2')
        body.append(t);tables.append(rows)
    def equation(value):
        import sys
        sys.path.insert(0,'D:/ECG-Experience-Runs/v7-paper-tools')
        from latex2mathml.converter import convert
        formula=value.strip().strip('$').strip()
        number=re.search(r'([（(]\d+[-－]\d+[）)])$',formula)
        if number:formula=formula[:number.start()].strip()
        formula=formula.replace(r'\arg\max',r'\operatorname{argmax}').replace(r'\argmax',r'\operatorname{argmax}').replace(r'\,1',r'\cdot 1')
        p=pbase('V3Equation')
        E.SubElement(E.SubElement(p,q('r')),q('tab'))
        try:
            mml=E.fromstring(convert(formula).encode())
            transform=E.XSLT(E.parse('C:/Program Files/Microsoft Office/root/Office16/MML2OMML.XSL'))
            result=transform(mml).getroot()
            assert not any('\\' in s for s in result.xpath('.//m:t/text()',namespaces=NS)),formula
            if result.tag=='{'+M+'}oMathPara':
                for child in result:p.append(deepcopy(child))
            else:p.append(result)
        except Exception:
            if '\\' in formula:raise
            om=E.SubElement(p,'{'+M+'}oMath');r=E.SubElement(om,'{'+M+'}r');E.SubElement(r,'{'+M+'}t').text=formula
        if number:
            E.SubElement(E.SubElement(p,q('r')),q('tab'))
            inline(p,number[0].replace('(','（').replace(')','）'),'V3Body')
        body.append(p);equations.append(value)
    lines=MD.read_text(encoding='utf-8').splitlines();i=0;english=False;started=False;refs=False
    while i<len(lines):
        line=lines[i].strip();i+=1
        if not line:continue
        if line.startswith('# ') and not started and not line.startswith('# 第'):continue
        if line.startswith('副标题：'):continue
        if line=='## 摘要':
            paragraph(TITLE,'V3Title');paragraph(SUBTITLE,'V3Subtitle');paragraph('摘  要','V3AbstractHeading');continue
        if line=='## Abstract':
            pagebreak();english=True;paragraph(EN_TITLE,'V3Subtitle');paragraph(EN_SUBTITLE,'V3Subtitle');paragraph('Abstract','V3AbstractHeading');continue
        if line=='<!--TOC-->':
            pagebreak();english=False;paragraph('目  录','V3TOCHeading')
            p=E.SubElement(body,q('p'))
            for kind,value in [('begin',None),(None,'TOC \\t "V3AbstractHeading,1,V3Chapter,1,V3Heading2,2,V3Heading3,3" \\h \\z'),('separate',None),('end',None)]:
                r=E.SubElement(p,q('r'));x=E.SubElement(r,q('instrText') if kind is None else q('fldChar'))
                if kind is None:x.text=value;x.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
                else:x.set(q('fldCharType'),kind)
            continue
        if line.startswith('# '):
            if not started:
                # Retain V6's exact frontmatter section boundary and page restart.
                p=deepcopy(front_end)
                for x in list(p):
                    if x.tag!=q('pPr'):p.remove(x)
                body.append(p);started=True
            anchor+=1;heading(line[2:],'V3Chapter',anchor);refs=line=='# 参考文献';continue
        if line.startswith('### '):anchor+=1;heading(line[4:],'V3Heading3',anchor);continue
        if line.startswith('## '):anchor+=1;heading(line[3:],'V3Heading2',anchor);continue
        if line.startswith('!['):
            match=re.fullmatch(r'!\[(.+)\]\((.+)\)',line);assert match,line
            figure(match[1],match[2]);continue
        if line.startswith('|'):
            group=[line]
            while i<len(lines) and lines[i].strip().startswith('|'):group.append(lines[i].strip());i+=1
            rows=[[v.strip() for v in s.strip('|').split('|')] for s in group if not re.fullmatch(r'\|[\s:|\-]+',s)]
            table(rows);continue
        if line.startswith('$$'):
            values=[line.strip('$ ')]
            if line=='$$':
                values=[]
                while i<len(lines) and lines[i].strip()!='$$':values.append(lines[i].strip());i+=1
                i+=1
            equation(' '.join(values));continue
        if re.match(r'表[0-9A-Z]+[-－]\d+\s',line) and next((x.strip() for x in lines[i:] if x.strip()),'').startswith('|'):
            paragraph(line,'V3Caption');continue
        paragraph(re.sub(r'^[-*] ','',line),'V3Reference' if refs else 'V3English' if english else 'V3Body')
    body.append(final_sect)
    parts['word/document.xml']=dump(doc);parts['word/_rels/document.xml.rels']=dump(rel);parts['[Content_Types].xml']=dump(cts)
    for n,b in list(parts.items()):
        if re.fullmatch(r'word/header\d+\.xml',n):parts[n]=b.replace('心拍分类与可视化系统设计'.encode(),TITLE.encode())
    OUT.parent.mkdir(exist_ok=True)
    with ZipFile(OUT,'w') as z:
        with ZipFile(REF) as original:
            for item in original.infolist():z.writestr(item,parts.pop(item.filename))
        for n,data in parts.items():z.writestr(n,data)
    with ZipFile(REF) as a,ZipFile(OUT) as b:
        changed=[n for n in a.namelist() if a.read(n)!=b.read(n)]
        assert a.read('word/styles.xml')==b.read('word/styles.xml')
        assert all(a.read(n)==b.read(n) for n in a.namelist() if n.startswith(('word/media/','word/footer')))
    report={'reference':str(REF),'output':str(OUT),'docx_sha256':sha(OUT.read_bytes()),'changed_existing_parts':changed,
            'style_part_identical':True,'all_original_media_and_footers_identical':True,'figures':images,'tables':len(tables),'equations':equations}
    (ROOT/'paper/v7/BUILD.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ['figures','equations']},ensure_ascii=False))

if __name__=='__main__':build()
