"""Read-only submission audit of the retained V6; write diagnostics separately."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import re

from lxml import etree as E
from docx import Document
from pypdf import PdfReader
import pdfplumber
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[2]
QA=ROOT/'paper/qa/v6_submission_20261210'
RENDER_DIR=Path('D:/ECG-Experience-Runs/paper-v6/reference-render')
STEM='ECG_AI_课程论文_完整研究版V6'
DOC=ROOT/f'paper/final/{STEM}.docx';PDF=DOC.with_suffix('.pdf')
MD=ROOT/f'paper/draft/{STEM}.md'
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','m':'http://schemas.openxmlformats.org/officeDocument/2006/math'}


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def norm(value):return re.sub(r'\s+','',value.replace('`','').replace('**',''))


def audit():
    QA.mkdir(parents=True,exist_ok=True)
    policy=json.loads((ROOT/'paper/version_policy.json').read_text(encoding='utf-8'))
    for f in policy['files']:assert sha(ROOT/f['path'])==f['sha256']
    document=Document(DOC);draft=MD.read_text(encoding='utf-8')
    with ZipFile(DOC) as z:
        assert z.testzip() is None
        tree=E.fromstring(z.read('word/document.xml'))
        all_paragraphs=[''.join(p.xpath('.//w:t/text()',namespaces=NS)) for p in tree.findall('.//w:p',NS)]
        text='\n'.join(all_paragraphs)
        headings=[]
        for p in tree.findall('.//w:p',NS):
            style=p.find('w:pPr/w:pStyle',NS)
            if style is not None and style.get('{'+NS['w']+'}val') in ['V3Chapter','V3Heading2','V3Heading3']:
                headings.append(''.join(p.xpath('.//w:t/text()',namespaces=NS)))
        toc=[]
        for link in tree.findall('.//w:hyperlink',NS):
            anchor=link.get('{'+NS['w']+'}anchor','')
            if anchor.startswith('_Toc'):
                values=link.xpath('.//w:t/text()',namespaces=NS)
                toc.append({'anchor':anchor,'text':''.join(values[:-1]).strip(),'page':values[-1]})
        bookmarks=set(tree.xpath('.//w:bookmarkStart/@w:name',namespaces=NS))
        assert len(toc)==57 and all(t['anchor'] in bookmarks for t in toc)
        assert len(tree.findall('.//m:oMath',NS))==7
        revisions={k:len(tree.findall('.//w:'+k,NS)) for k in ['ins','del','commentRangeStart']}
        assert not any(revisions.values()),revisions
        missing_media=[]
        for n in z.namelist():
            if n.endswith('.rels'):
                rel=E.fromstring(z.read(n))
                for item in rel:
                    target=item.get('Target','')
                    if item.get('Type','').endswith('/image'):
                        from posixpath import normpath,dirname,join
                        part=join(dirname(dirname(n)),target)
                        if normpath(part) not in z.namelist():missing_media.append(part)
        assert not missing_media,missing_media
        header_parts=[E.fromstring(z.read(n)) for n in z.namelist() if n.startswith('word/header') and n.endswith('.xml')]
        header_text='\n'.join(''.join(part.xpath('.//w:t/text()|.//w:instrText/text()',namespaces=NS)) for part in header_parts)
        format_findings=[]
        if '课程论文' in text and '本科生毕业设计' in header_text:
            format_findings.append({'id':'course_cover_vs_thesis_header','severity':'minor_format_inconsistency',
                'cover':'医学人工智能课程论文','body_header':'福州大学本科生毕业设计（论文）',
                'verified_physical_pdf_pages':[7,9,19,49],
                'recommendation':'按课程论文提交前，建议统一继承的毕业设计页眉；原件未修改。'})
    reader=PdfReader(PDF);assert len(reader.pages)==50
    pdf_text=[p.extract_text() or '' for p in reader.pages]
    assert all(len(s.strip())>20 for s in pdf_text)
    for token in ['待填写','待补充','TODO','TBD','CITATION NEEDED','Error!','错误!未定义书签','目录由Word更新']:
        assert token not in text and token not in '\n'.join(pdf_text),token
    assert all(s in norm(text).upper() for s in ['吴江彬','102400329','摘要','ABSTRACT','参考文献','致谢','结论'])
    assert all(s in text for s in ['第1章','第2章','第3章','第4章','第5章','第6章'])
    figures=re.findall(r'^!\[(图\d+-\d+)\b.*?\]\((.*?)\)',draft,re.M)
    assert len(figures)==len({f[0] for f in figures})==26
    assert all((MD.parent/path).resolve().is_file() for _,path in figures)
    captions=re.findall(r'^(表\d+-\d+)\s+.*$',draft,re.M)
    assert len(captions)==len(set(captions))==len(document.tables)==25
    md_tables=[];current=[]
    for line in draft.splitlines()+['']:
        if line.startswith('|'):
            cells=[c.strip() for c in line.strip().strip('|').split('|')]
            if not all(re.fullmatch(r':?-+:?',c or ' ') for c in cells):current.append(cells)
        elif current:md_tables.append(current);current=[]
    assert len(md_tables)==25
    table_checks=[]
    for i,(source,table) in enumerate(zip(md_tables,document.tables),1):
        actual=[[c.text for c in row.cells] for row in table.rows]
        # Merged header cells repeat their value in python-docx. The V6 uses rectangular data tables.
        equal=len(source)==len(actual) and all([norm(x) for x in a]==[norm(x) for x in b] for a,b in zip(source,actual))
        table_checks.append({'table':i,'rows':len(actual),'matches_markdown':equal})
    refs=[int(m[1]) for p in all_paragraphs if (m:=re.match(r'^\[(\d+)\]\s',p))]
    assert refs==list(range(1,17)),refs
    body=text.split('\n参考文献\n')[0]
    citations=set()
    for c in re.findall(r'\[(\d+(?:[,，]\d+)*)\]',body):citations.update(map(int,re.split('[,，]',c)))
    assert citations==set(range(1,17)),citations
    page_checks=[];footer_pages={};toc_checks=[]
    with pdfplumber.open(PDF) as pdf:
        for i,page in enumerate(pdf.pages,1):
            outside=[c for c in page.chars+page.images if c['x0'] < -1 or c['top'] < -1 or c['x1']>page.width+1 or c['bottom']>page.height+1]
            assert not outside,('outside page',i)
            footer=(page.crop((0,page.height-45,page.width,page.height)).extract_text() or '').strip()
            page_checks.append({'physical_page':i,'footer':footer,'text_characters':len(pdf_text[i-1]),'outside_blocks':len(outside)})
            if re.fullmatch(r'\d+',footer):footer_pages[int(footer)]=i
        for t in toc:
            if not t['page'].isdigit():continue
            physical=footer_pages.get(int(t['page']))
            found=False
            if physical:
                lines=(pdf.pages[physical-1].extract_text() or '').splitlines()
                target=norm(t['text'])
                found=any(target==norm(''.join(lines[j:j+k])) for j in range(len(lines)) for k in [1,2,3])
            toc_checks.append({**t,'physical_page':physical,'heading_on_printed_page':found})
    before={p:sha(p) for p in [DOC,PDF,MD]}
    # Re-run the existing 135 numerical comparisons; redirect its report without touching original QA.
    source=(ROOT/'paper/tools/audit_v6_evidence.py').read_text(encoding='utf-8')
    source=source.replace("(ROOT/'paper/qa/v6/evidence_audit.json')","(QA/'evidence_audit.json')")
    namespace={'__file__':str(ROOT/'paper/tools/audit_v6_evidence.py'),'__name__':'v6_submission_numeric_audit','QA':QA}
    exec(compile(source,'audit_v6_evidence.py','exec'),namespace);namespace['main']()
    assert before=={p:sha(p) for p in before}
    sync=[]
    for f in policy['files']:
        target=Path(policy['sync_directory'])/f['path']
        sync.append({'path':str(target),'exists':target.exists(),'sha256_matches':target.exists() and sha(target)==f['sha256']})
    render_dir=RENDER_DIR
    images=sorted(render_dir.glob('page-*.png'),key=lambda p:int(p.stem.rsplit('-',1)[1]))
    assert len(images)==50
    sheets=QA/'sheets';sheets.mkdir(exist_ok=True)
    width,height=Image.open(images[0]).size
    for start in range(0,len(images),6):
        canvas=Image.new('RGB',(width*3,(height+20)*2),'#dbe4eb');draw=ImageDraw.Draw(canvas)
        for k,path in enumerate(images[start:start+6]):
            im=Image.open(path).convert('RGB');assert im.size==(width,height),im.size
            x=(k%3)*width;y=(k//3)*(height+20)
            canvas.paste(im,(x,y+20));draw.text((x+10,y+3),path.stem,fill='black')
        canvas.save(sheets/f'sheet-{start//6+1}.png')
    review_path=QA/'visual_review.json'
    review=json.loads(review_path.read_text(encoding='utf-8')) if review_path.exists() else {}
    reviewed=review.get('docx_sha256')==sha(DOC) and review.get('pdf_sha256')==sha(PDF) and review.get('pages_checked')==list(range(1,51))
    result={'status':('COMPLETE_WITH_FORMAT_NOTE' if format_findings else 'PASS') if reviewed else 'STRUCTURE_PASS_VISUAL_PENDING',
        'originals_unchanged':True,'pages':50,'figures':26,'tables':25,'native_equations':7,
        'references':refs,'body_citations':sorted(citations),'toc_entries':len(toc),'toc_page_checks':toc_checks,
        'all_toc_headings_on_cached_pages':all(c['heading_on_printed_page'] for c in toc_checks),
        'table_checks':table_checks,'all_docx_tables_match_markdown':all(c['matches_markdown'] for c in table_checks),
        'pending_revisions_or_comments':revisions,'page_geometry':page_checks,'d_drive_v6_sync':sync,
        'docx_sha256':sha(DOC),'pdf_sha256':sha(PDF),'source_sha256':sha(MD),
        'cover_paragraphs':all_paragraphs[:25],'headings':headings,'render_source':str(render_dir),
        'visual_pages_checked':review.get('pages_checked',[]) if reviewed else [],'format_findings':format_findings,
        'review_scope':'Completeness and readiness as a course project paper; no institution-specific rubric supplied.',
        'content_verdict':'完整；按课程论文提交前建议统一一处页眉。' if format_findings else '完整；页眉已统一，满足课程项目论文的基本提交条件。',
        'paper_modified':bool(policy.get('header_revision')),'header_revision':policy.get('header_revision')}
    (QA/'check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    (QA/'extracted_pdf.txt').write_text('\n\n'.join(pdf_text),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ['toc_page_checks','table_checks','page_geometry','headings','cover_paragraphs']},ensure_ascii=False))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,default=QA);parser.add_argument('--render-dir',type=Path,default=RENDER_DIR)
    args=parser.parse_args();QA=args.output_dir.resolve();RENDER_DIR=args.render_dir.resolve();audit()
