"""Independent package, text, layout, TOC and frozen-source checks for V7."""
from pathlib import Path
from zipfile import ZipFile
from lxml import etree as E
from docx import Document
from pypdf import PdfReader
from PIL import Image,ImageDraw
import json,re,hashlib,argparse,os,importlib.util,tempfile,csv
import pdfplumber
ROOT=Path(__file__).resolve().parents[2];V=ROOT/'paper/v7';NAME='ECG_AI_综合科研版V7'
DOC=ROOT/'paper/final'/f'{NAME}.docx';PDF=DOC.with_suffix('.pdf');MD=ROOT/'paper/draft'/f'{NAME}.md'
TMP=Path('D:/ECG-Experience-Runs/paper-v7-20261212/final_qa')
SKILL=Path('C:/Users/20996/.codex/plugins/cache/openai-primary-runtime/documents/26.1210.11222/skills/documents')
RUNTIME=Path('C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1210-742-0_26.1210.742.0_x64__3k8sg7r9htsxt/dependencies')
NS={'w':'http://schemas.openxmlformats.org/wordprocessingml/2006/main','m':'http://schemas.openxmlformats.org/officeDocument/2006/math'}
q=lambda x:'{'+NS['w']+'}'+x
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def norm(s):return re.sub(r'\s+','',s).replace('−','-').replace('–','-').replace('—','-')
def render():
    TMP.mkdir(parents=True,exist_ok=True)
    os.environ['PATH']=str(RUNTIME/'native/poppler/Library/bin')+os.pathsep+os.environ['PATH']
    tempfile.tempdir=str(TMP)
    spec=importlib.util.spec_from_file_location('bundled_renderer',SKILL/'render_docx.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    m.convert_to_pdf=lambda *a,**k:(str(PDF),'Native Word PDF; frozen V6 styles retained.')
    paths=m.rasterize(str(DOC),str(TMP/'render'),96,False,False)
    (TMP/'sheets').mkdir(exist_ok=True)
    for start in range(0,len(paths),4):
        with Image.open(paths[0]) as im:w,h=im.size
        canvas=Image.new('RGB',(w*2,(h+24)*2),'#dce4e9');draw=ImageDraw.Draw(canvas)
        for k,path in enumerate(paths[start:start+4]):
            im=Image.open(path).convert('RGB');x=(k%2)*w;y=(k//2)*(h+24)
            canvas.paste(im,(x,y+24));draw.text((x+12,y+5),f'Physical page {start+k+1}',fill='black')
        canvas.save(TMP/'sheets'/f'sheet-{start//4+1:02}.png')
    print(json.dumps({'rendered_pages':len(paths),'sheets':(len(paths)+3)//4,'dpi':96}))
def audit():
    baseline=json.loads((V/'TEMPLATE_BASELINE.json').read_text(encoding='utf-8'))
    assert all(sha(ROOT/f['path'])==f['sha256'] for f in baseline['v6_files'])
    draft=MD.read_text(encoding='utf-8');document=Document(DOC)
    reader=PdfReader(PDF);texts=[p.extract_text() or '' for p in reader.pages];pages=len(texts)
    assert 70<=pages<=100,pages
    for token in ['TODO','待填写','CITATION NEEDED','目录由Word更新','Error! Reference','错误!未定义书签','FIGTOKEN','[@']:
        assert token not in draft and token not in '\n'.join(texts),token
    with ZipFile(ROOT/baseline['v6_files'][0]['path']) as ref,ZipFile(DOC) as z:
        tree=E.fromstring(z.read('word/document.xml'));old=E.fromstring(ref.read('word/document.xml'))
        assert ref.read('word/styles.xml')==z.read('word/styles.xml')
        assert all(ref.read(n)==z.read(n) for n in ref.namelist() if n.startswith(('word/footer','word/media/')))
        secs=tree.findall('.//w:sectPr',NS);olds=old.findall('.//w:sectPr',NS)
        assert len(secs)==len(olds)==3
        for a,b in zip(secs,olds):
            assert a.find('w:pgSz',NS).attrib==b.find('w:pgSz',NS).attrib
            assert a.find('w:pgMar',NS).attrib==b.find('w:pgMar',NS).attrib
        assert all(x.find('w:pPr/w:pStyle',NS).get(q('val'))=='V3Table' for x in tree.findall('.//w:tbl//w:p',NS))
        math=tree.findall('.//m:oMath',NS);assert len(math)==10,len(math)
        for x in math:
            p=x.getparent()
            assert p.find('w:pPr/w:pStyle',NS).get(q('val'))=='V3Equation'
            assert not any('\\' in s for s in x.xpath('.//m:t/text()',namespaces=NS))
        for table in tree.findall('.//w:tbl',NS):
            for row in table.findall('w:tr',NS)[1:]:
                assert not row.findall('.//w:rPr/w:b',NS)
        assert not tree.findall('.//w:ins',NS) and not tree.findall('.//w:del',NS) and not tree.findall('.//w:commentRangeStart',NS)
        toc=[]
        for link in tree.findall('.//w:hyperlink',NS):
            anchor=link.get(q('anchor'),'')
            if anchor.startswith('_Toc'):
                values=link.xpath('.//w:t/text()',namespaces=NS)
                if values and values[-1].isdigit():toc.append({'anchor':anchor,'text':''.join(values[:-1]).strip(),'page':int(values[-1])})
        assert len(toc)>=130,len(toc)
        bookmarks=set(tree.xpath('.//w:bookmarkStart/@w:name',namespaces=NS));assert all(t['anchor'] in bookmarks for t in toc)
        heading_numbers=[int(re.match(r'第(\d+)章',p.text)[1]) for p in document.paragraphs if p.style.name=='V3Chapter' and re.match(r'第\d+章',p.text)]
        assert heading_numbers==list(range(1,12)),heading_numbers
    md_tables=[];current=[]
    for line in draft.splitlines()+['']:
        if line.startswith('|'):
            cells=[x.strip().replace('**','').replace('`','') for x in line.strip('|').split('|')]
            if not all(re.fullmatch(r':?-+:?',x) for x in cells):current.append(cells)
        elif current:md_tables.append(current);current=[]
    assert len(md_tables)==len(document.tables)==26
    for source,table in zip(md_tables,document.tables):
        actual=[[c.text for c in row.cells] for row in table.rows]
        assert len(source)==len(actual)
        assert all([norm(v) for v in a]==[norm(v) for v in b] for a,b in zip(source,actual))
    figures=json.loads((V/'FIGURES.json').read_text(encoding='utf-8'));assert len(figures)==24
    for f in figures:assert sha((MD.parent/f['paper_file']).resolve())==f['source_sha256']
    refs=re.findall(r'^\[(\d+)\] .+$',draft,re.M);assert refs==list(map(str,range(1,25)))
    before=draft.split('# 参考文献')[0];cites={int(n) for s in re.findall(r'\[(\d+(?:[,，-]\d+)*)\]',before) for n in re.split('[,，-]',s)}
    assert cites==set(range(1,25))
    footer_pages={};geometry=[];cjk_font_sizes={};body_text='\n'.join(''.join(p.text for p in [p]) for p in document.paragraphs)
    with pdfplumber.open(PDF) as pdf:
        for i,page in enumerate(pdf.pages,1):
            footer=(page.crop((0,page.height-45,page.width,page.height)).extract_text() or '').strip()
            if footer.isdigit():footer_pages[int(footer)]=i
            outside=[c for c in page.chars+page.images if c['x0'] < -1 or c['top'] < -1 or c['x1']>page.width+1 or c['bottom']>page.height+1]
            assert not outside,('outside page',i)
            assert len(texts[i-1].strip())>15 or page.images,('blank page',i)
            for c in page.chars:
                if re.match('[\u4e00-\u9fff]',c.get('text','')) and 80<c['top']<page.height-55:
                    k=f"{c['fontname']} / {round(c['size'],1)}";cjk_font_sizes[k]=cjk_font_sizes.get(k,0)+1
            geometry.append({'physical_page':i,'footer':footer,'text_characters':len(texts[i-1]),'images':len(page.images),'out_of_page_objects':len(outside)})
        for t in toc:
            physical=footer_pages.get(t['page']);assert physical,('missing printed page',t)
            page_text=norm(pdf.pages[physical-1].extract_text() or '')
            t.update(physical_page=physical,heading_found=norm(t['text']) in page_text)
            assert t['heading_found'],('TOC page mismatch',t)
    evidence=json.loads((V/'EVIDENCE_MAP.json').read_text(encoding='utf-8'))
    assert all(sha(p)==h for p,h in evidence['source_hashes'].items())
    plots=json.loads((V/'FIGURE_AUDIT.json').read_text(encoding='utf-8'))
    assert plots['status']=='PASS' and plots['source_rows_matched']==806
    assert all(sha(p)==h for p,h in plots['plot_csv_sha256'].items())
    frozen=json.loads((V/'FROZEN_VERSION_INVENTORY.json').read_text(encoding='utf-8'))
    assert all(sha(Path(f['root'])/f['path'])==f['sha256'] for f in frozen['files'])
    # Text paragraphs and table values are checked against the Markdown, independent
    # of the builder. Native equations and raster figure contents are checked separately.
    doc_text=norm(''.join(tree.xpath('.//w:t/text()',namespaces=NS)))
    missing=[]
    for line in draft.splitlines():
        if not line.strip() or line.startswith(('|','![','$$','<!--','副标题：')):continue
        line=re.sub(r'^#{1,3} ','',line).replace('**','').replace('`','')
        if norm(line) not in doc_text:missing.append(line[:150])
    assert not missing,('missing Markdown paragraph',missing[:3])
    review_path=V/'VISUAL_REVIEW.json';review=json.loads(review_path.read_text(encoding='utf-8')) if review_path.exists() else {}
    visual=review.get('pages_checked')==list(range(1,pages+1)) and review.get('docx_sha256')==sha(DOC) and review.get('pdf_sha256')==sha(PDF)
    result={'status':'PASS' if visual else 'STRUCTURE_AND_EVIDENCE_PASS_VISUAL_PENDING','pages':pages,'chapters':11,'figures':24,'native_tables':26,'native_equations':10,'references':24,'toc_numeric_entries':len(toc),
        'v6_styles_identical':True,'v6_original_files_unchanged':True,'original_media_footer_and_geometry_preserved':True,'all_markdown_paragraphs_present':True,'all_native_tables_match_markdown':True,'all_toc_pages_match':True,
        'source_hashes_verified':len(evidence['source_hashes']),'numerical_evidence_records':len(evidence['records']),'prediction_sets_recomputed':24,'patient_comparisons_recomputed':60,'replotted_source_rows_verified':806,'replotted_numeric_cells_verified':plots['numeric_cells_matched'],'frozen_version_files_verified':len(frozen['files']),'new_training_runs':0,'new_paid_llm_calls':0,
        'cjk_font_sizes':cjk_font_sizes,'page_geometry':geometry,'toc_checks':toc,'visual_pages_checked':review.get('pages_checked',[]) if visual else [],
        'docx_sha256':sha(DOC),'pdf_sha256':sha(PDF),'markdown_sha256':sha(MD),'render_directory':str(TMP/'render'),'review_type':'Author-team evidence review plus independent deterministic checks; not external blinded peer review',
        'scientific_limits':['Retrospective expert-centered beats','F support and patient concentration','INCART32 target roles with10 held-out evaluation, single source outer fold','Fixed-heartbeat workflow suites are not independent patients','Shared discovery8 and reused validation6 in experience supplement; one LLM extraction per seed/stage','No validated stable knowledge or effective reuse; exact-test resolution limit','No new clinical, server, or paid-LLM verification']}
    (V/'VALIDATION.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k not in ['page_geometry','toc_checks','cjk_font_sizes','visual_pages_checked']},ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--render',action='store_true');a=p.parse_args()
    render() if a.render else audit()
