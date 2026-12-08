"""Check V7 against the unchanged V6 course-paper package and scientific content."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import posixpath
from zipfile import ZipFile

from lxml import etree as E
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS = {'w': W, 'r': R}
REF = ROOT / 'paper/final/ECG_AI_课程论文_完整研究版V6.docx'
FINAL = ROOT / 'paper/final/MedArtIntel_V7_RL_ECG_Agent_Research.docx'
MD = FINAL.with_suffix('.md')
QA = ROOT / '.test_tmp/v7_v6_format_20261208'


def package(path):
    with ZipFile(path) as archive:
        assert archive.testzip() is None
        return {n: archive.read(n) for n in archive.namelist()}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def signature(node):
    return (node.tag, sorted(node.attrib.items()), node.text or '', [signature(c) for c in node])


def text(node):
    return ''.join(node.xpath('.//w:t/text()', namespaces=NS))


def normalized(value):
    return re.sub(r'\s+', '', value)


def tables(markdown):
    result = []
    lines = markdown.splitlines(); i = 0
    while i < len(lines):
        if not lines[i].strip().startswith('|'):
            i += 1; continue
        block = []
        while i < len(lines) and lines[i].strip().startswith('|'):
            block.append(lines[i]); i += 1
        result.append([[v.strip() for v in line.strip().strip('|').split('|')]
                       for line in block if not re.fullmatch(r'[\s|:\-]+', line)])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-markdown', type=Path)
    parser.add_argument('--require-private-inputs', action='store_true', help='Also require the locally retained original API audit file.')
    parser.add_argument('--output', type=Path, default=QA / 'format_check.json')
    args = parser.parse_args()
    original, final = package(REF), package(FINAL)
    assert sha(REF.read_bytes()) == '93ec8da79f500ec5810f4143270e1c9ab748507e0683895ef7771a9c09d534a2'
    allowed = {'word/document.xml', 'word/_rels/document.xml.rels', 'word/header4.xml', 'docProps/core.xml'}
    preserved = [name for name in original if name not in allowed]
    assert all(original[name] == final[name] for name in preserved), 'A preserve-only V6 package part changed.'
    assert final['word/styles.xml'] == original['word/styles.xml']
    a, b = E.fromstring(original['word/document.xml']), E.fromstring(final['word/document.xml'])
    ab, bb = a.find('w:body', NS), b.find('w:body', NS)
    for index in range(21):
        left, right = deepcopy(ab[index]), deepcopy(bb[index])
        if index in (5, 6, 19):
            for el in list(left.iter('{' + W + '}t')) + list(right.iter('{' + W + '}t')):
                el.text = ''
        assert signature(left) == signature(right), ('Cover formatting changed', index)
    assert text(bb[5]) == '题    目：基于深度强化学习的心电分析智能体'
    assert text(bb[6]) == '自适应证据获取与决策策略研究'
    assert text(bb[19]) == '2026年12月8日'
    sa, sb = a.findall('.//w:sectPr', NS), b.findall('.//w:sectPr', NS)
    assert len(sa) == len(sb) == 3
    assert all(signature(x) == signature(y) for x, y in zip(sa, sb)), 'Page geometry or numbering changed.'
    old_rel = {x.get('Id'): dict(x.attrib) for x in E.fromstring(original['word/_rels/document.xml.rels'])}
    new_rel = {x.get('Id'): dict(x.attrib) for x in E.fromstring(final['word/_rels/document.xml.rels'])}
    assert all(new_rel.get(k) == v for k, v in old_rel.items()), 'An original V6 relationship changed.'
    # Regression for the observed citation-font cloning defect.
    ordinary = 0
    for p in b.findall('.//w:p', NS):
        role = p.find('w:pPr/w:pStyle', NS)
        if role is None or role.get('{' + W + '}val') != 'V3Body':
            continue
        for run in p.findall('w:r', NS):
            value = text(run)
            if not value or re.fullmatch(r'\[\d+(?:[-,]\d+)*\]', value):
                continue
            vert = run.find('w:rPr/w:vertAlign', NS)
            size = run.find('w:rPr/w:sz', NS)
            assert vert is None or vert.get('{' + W + '}val') == 'baseline', value[:30]
            assert size is None or size.get('{' + W + '}val') == '24', value[:30]
            ordinary += 1
    assert ordinary > 50
    source = MD.read_text(encoding='utf-8')
    current_tables = tables(source)
    assert len(current_tables) == 14
    native_tables = b.findall('.//w:tbl', NS)
    assert len(native_tables) == 14
    for expected, table in zip(current_tables, native_tables):
        actual = [[text(c) for c in row.findall('w:tc', NS)] for row in table.findall('w:tr', NS)]
        assert actual == expected, ('Native table values differ', expected[0])
    image_sources = re.findall(r'^!\[[^\]]+\]\(([^)]+)\)', source, re.M)
    image_refs = b.xpath('.//w:drawing//a:blip/@r:embed', namespaces={**NS, 'a': 'http://schemas.openxmlformats.org/drawingml/2006/main'})
    assert len(image_sources) == len(image_refs) == 5
    for source_path, relation_id in zip(image_sources, image_refs):
        image_part = posixpath.normpath('word/' + new_rel[relation_id]['Target'])
        assert final[image_part] == (MD.parent / source_path).resolve().read_bytes(), ('Wrong scientific image', source_path)
    if args.baseline_markdown:
        previous = args.baseline_markdown.read_text(encoding='utf-8')
        old_tables = tables(previous)
        assert len(old_tables) == 10
        offset = 0
        for index, old in enumerate(old_tables):
            if index == 2:
                groups = [[0, 1, 2, 3], [0, 4, 5, 6, 7, 8], [0, 9, 10]]
            elif index == 6:
                groups = [[0, 1, 2], [0, 3, 4, 5], [0, 6, 7, 8]]
            else:
                groups = [list(range(len(old[0])))]
            for columns in groups:
                assert current_tables[offset] == [[row[c] for c in columns] for row in old]
                offset += 1
        before_abstract = previous.split('## 摘要', 1)[1].split('## 第一章', 1)[0].strip()
        after_abstract = source.split('## 摘要', 1)[1].split('## Abstract', 1)[0].strip()
        assert before_abstract == after_abstract
    reader = PdfReader(FINAL.with_suffix('.pdf'))
    texts = [p.extract_text() or '' for p in reader.pages]
    assert not any('心拍分类与可视化系统设计' in t for t in texts)
    assert all(abs(float(p.mediabox.width) - 595.3) < 1 and abs(float(p.mediabox.height) - 841.9) < 1 for p in reader.pages)
    assert not any(value in '\n'.join(texts) for value in ['目录由Word更新', 'Error!', '错误!未定义书签'])
    fonts = []
    for page in reader.pages:
        def capture(value, cm, tm, font, size):
            if '传统心电分类' in value:
                fonts.append({'points': size, 'font': str(font.get('/BaseFont', '')) if font else ''})
        page.extract_text(visitor_text=capture)
    assert fonts and all(abs(x['points'] - 12) < .01 for x in fonts), fonts
    assert all('SimSun' in x['font'] for x in fonts), fonts
    anchors = b.xpath('.//w:hyperlink/@w:anchor', namespaces=NS)
    bookmarks = {x.get('{' + W + '}name'): x for x in b.findall('.//w:bookmarkStart', NS)}
    assert len(anchors) == 32 and all(x in bookmarks for x in anchors)
    page_numbers = []
    for value in texts:
        first = [x.strip() for x in value.splitlines() if x.strip()][:4]
        page_numbers.append(next((x for x in first if re.fullmatch(r'\d+|[IVXLCDM]+', x)), None))
    toc_checks = []
    for p in b.findall('.//w:p', NS):
        links = p.findall('.//w:hyperlink', NS)
        if not links:
            continue
        anchor = links[0].get('{' + W + '}anchor')
        bookmark = bookmarks[anchor]
        heading = bookmark
        while heading.tag != '{' + W + '}p':
            heading = heading.getparent()
        heading_text = text(heading)
        values = p.xpath('.//w:t/text()', namespaces=NS)
        cached_page = values[-1].strip()
        matches = [i + 1 for i, (num, content) in enumerate(zip(page_numbers, texts))
                   if num == cached_page and normalized(heading_text) in normalized(content)
                   and '目  录' not in content]
        assert matches, (heading_text, cached_page)
        toc_checks.append({'heading': heading_text, 'page_label': cached_page, 'physical_page': matches[0]})
    protected = json.loads((ROOT / 'paper/qa/v7_api_sync_20261208.json').read_text(encoding='utf-8'))['protected_sha256']
    checked_inputs = {}
    private_missing = []
    for name, expected in protected.items():
        path = ROOT / name
        if path.is_file():
            assert sha(path.read_bytes()) == expected, name
            checked_inputs[name] = expected
        else:
            assert name == 'results/rl_agent/llm/evaluation.json' and not args.require_private_inputs, name
            private_missing.append(name)
    for value in ['31/40', '22/40', '47/48', '9/9', '212/215', '214/215', '1,325,365']:
        assert value in source and value in '\n'.join(texts), value
    assert not any(x in source.lower() for x in ['jojocode', 'sk-'])
    report = {'status': 'STRUCTURAL_PASS_VISUAL_REVIEW_PENDING', 'pages': len(texts), 'tables': 14, 'figures': 5,
              'reference_sha256': sha(REF.read_bytes()), 'template_styles_unchanged': True,
              'preserved_parts': len(preserved), 'preserved_parts_sha256': {n: sha(original[n]) for n in preserved},
              'cover_format_unchanged': True, 'section_geometry_and_page_numbering_unchanged': True,
              'ordinary_body_runs_checked': ordinary, 'pdf_body_font_check': fonts,
              'original_table_values_preserved': bool(args.baseline_markdown),
              'embedded_scientific_figures_match_source': True,
              'toc_links_verified': len(toc_checks), 'toc_page_checks': toc_checks,
              'protected_scientific_inputs': protected, 'new_api_requests': 0,
              'scientific_inputs_checked': checked_inputs,
              'private_inputs_not_in_publication': private_missing,
              'artifacts': {p.name: sha(p.read_bytes()) for p in [MD, FINAL, FINAL.with_suffix('.pdf')]}}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode())
    print(json.dumps({k: report[k] for k in ['status', 'pages', 'tables', 'figures', 'preserved_parts', 'ordinary_body_runs_checked', 'toc_links_verified']}, ensure_ascii=False))


if __name__ == '__main__':
    main()
