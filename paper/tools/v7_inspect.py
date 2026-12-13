from pathlib import Path
from zipfile import ZipFile
from lxml import etree as ET
import json,hashlib
ROOT=Path(__file__).resolve().parents[2]
REMOTE=Path('D:/ECG-Experience-Runs/github_main_f7e38a9_20261210')
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
V=ROOT/'paper/v7';V.mkdir(exist_ok=True)
paths=['paper/final/ECG_AI_课程论文_完整研究版V6.docx','paper/final/ECG_AI_课程论文_完整研究版V6.pdf','paper/draft/ECG_AI_课程论文_完整研究版V6.md']
files=[]
for p in paths:
    a=(ROOT/p).read_bytes();b=(REMOTE/p).read_bytes();assert a==b,p
    files.append({'path':p,'sha256':hashlib.sha256(a).hexdigest(),'bytes':len(a)})
with ZipFile(ROOT/paths[0]) as z:
    d=ET.fromstring(z.read('word/document.xml'));s=ET.fromstring(z.read('word/styles.xml'))
    ps=[]
    for i,p in enumerate(d.findall('w:body/w:p',NS)):
        st=p.find('w:pPr/w:pStyle',NS)
        ps.append({'i':i,'style':st.get('{'+NS['w']+'}val') if st is not None else '',
                   'text':''.join(p.xpath('.//w:t/text()',namespaces=NS))[:130],
                   'section':p.find('w:pPr/w:sectPr',NS) is not None})
    inventory={n:{'bytes':len(z.read(n)),'sha256':hashlib.sha256(z.read(n)).hexdigest()} for n in z.namelist()}
    styles=[ET.tostring(x,encoding='unicode') for x in s if x.get('{'+NS['w']+'}styleId','').startswith('V3')]
    report={'v6_files':files,'parts':inventory,'paragraphs':ps,'styles':styles,'sections':[ET.tostring(x,encoding='unicode') for x in d.findall('.//w:sectPr',NS)]}
    (V/'TEMPLATE_BASELINE.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'v6_hashes_identical':True,'parts':len(inventory),'first_paragraphs':ps[:33],'sections':len(report['sections'])},ensure_ascii=False))
