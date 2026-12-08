"""Build V7 content inside the retained V6 course-paper package, without restyling it."""
from __future__ import annotations

import argparse
from copy import deepcopy
from io import BytesIO
import hashlib
import json
from pathlib import Path
import posixpath
import re
from zipfile import ZipFile, ZIP_DEFLATED

from docx import Document
from docx.shared import Inches
from lxml import etree as E
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
REFERENCE = ROOT / 'paper/final/ECG_AI_课程论文_完整研究版V6.docx'
REFERENCE_SHA = '93ec8da79f500ec5810f4143270e1c9ab748507e0683895ef7771a9c09d534a2'
SOURCE = ROOT / 'paper/final/MedArtIntel_V7_RL_ECG_Agent_Research.md'
OUTPUT = SOURCE.with_suffix('.docx')
QA = ROOT / '.test_tmp/v7_v6_format_20261208'
W = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS = {'w': W, 'r': R}


def tag(name):
    return '{' + W + '}' + name


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(path):
    with ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def save_package(path, parts):
    path.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(path, 'w', ZIP_DEFLATED) as archive:
        for name, data in parts.items():
            archive.writestr(name, data)


def xml_bytes(node):
    return E.tostring(node, encoding='UTF-8', xml_declaration=True, standalone=True)


def style_id(p):
    value = p.find('w:pPr/w:pStyle', NS)
    return value.get(tag('val')) if value is not None else None


def clean(text):
    return re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', text.replace('**', '').replace('`', '')).strip()


def paragraph(pattern, text, citation_rpr=None):
    """Clone the reference paragraph and character properties into an editable text slot."""
    p = E.Element(tag('p'))
    ppr = pattern.find('w:pPr', NS)
    if ppr is not None:
        p.append(deepcopy(ppr))
    # The first *text run* controls ordinary text. A later citation may carry
    # superscript/6 pt properties and must never become the paragraph's base font.
    source_run = next((x for x in pattern.findall('w:r', NS) if x.find('w:t', NS) is not None), None)
    rpr = source_run.find('w:rPr', NS) if source_run is not None else None
    value = clean(text)
    segments = re.split(r'(\[\d+(?:[-,]\d+)*\])', value) if citation_rpr is not None else [value]
    for segment in segments:
        if not segment:
            continue
        run = E.SubElement(p, tag('r'))
        props = citation_rpr if citation_rpr is not None and re.fullmatch(r'\[\d+(?:[-,]\d+)*\]', segment) else rpr
        if props is not None:
            run.append(deepcopy(props))
        t = E.SubElement(run, tag('t'))
        t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        t.text = segment
    return p


def replace_text(node, old, new):
    hits = [t for t in node.iter(tag('t')) if old in (t.text or '')]
    if len(hits) != 1:
        raise ValueError(f'Unambiguous template slot required: {old}')
    hits[0].text = hits[0].text.replace(old, new)


def build():
    if sha(REFERENCE.read_bytes()) != REFERENCE_SHA:
        raise ValueError('V6 reference changed; re-audit before building.')
    QA.mkdir(parents=True, exist_ok=True)
    original = package(REFERENCE)
    document = Document(REFERENCE)
    body = document._element.body
    source_elements = [deepcopy(el) for el in body]
    patterns = {}
    for element in source_elements:
        role = style_id(element)
        if role and role not in patterns:
            patterns[role] = element
    # The main-text paragraph pattern, rather than an abstract-specific direct override.
    patterns['V3Body'] = next(el for el in source_elements[98:] if style_id(el) == 'V3Body')
    citation_rpr = next(rp for el in source_elements if style_id(el) == 'V3Body'
                        for rp in el.findall('.//w:rPr', NS)
                        if rp.find('w:vertAlign', NS) is not None
                        and rp.find('w:vertAlign', NS).get(tag('val')) == 'superscript')
    for kind, prefix in [('V3FigureCaption', '图'), ('V3TableCaption', '表')]:
        patterns[kind] = next(el for el in source_elements if style_id(el) == 'V3Caption'
                             and ''.join(x.text or '' for x in el.iter(tag('t'))).startswith(prefix))
    table_patterns = {}
    for element in source_elements:
        if element.tag == tag('tbl'):
            count = len(element.find('w:tblGrid', NS))
            table_patterns.setdefault(count, element)
    cover = [deepcopy(x) for x in source_elements[:21]]
    main_title = '基于深度强化学习的心电分析智能体'
    subtitle = '自适应证据获取与决策策略研究'
    replace_text(cover[5], '心拍分类与可视化系统设计', main_title)
    replace_text(cover[6], '形态与历史节律融合及患者独立可靠性分析', subtitle)
    date_nodes = cover[19].xpath('.//w:t')
    assert [x.text for x in date_nodes] == ['2026', '年', '11', '月', '19', '日']
    date_nodes[2].text = '12'
    date_nodes[4].text = '8'
    last_section = deepcopy(source_elements[-1])
    for el in list(body):
        body.remove(el)
    for el in cover:
        body.append(el)
    body.append(last_section)

    def add(node):
        body.insert(len(body) - 1, node)
        return node

    def add_p(role, text):
        return add(paragraph(patterns[role], text, citation_rpr if role == 'V3Body' else None))

    text = SOURCE.read_text(encoding='utf-8')
    cn = text.split('## 摘要', 1)[1].split('## Abstract', 1)[0]
    en = text.split('## Abstract', 1)[1].split('<!--TOC-->', 1)[0]
    add_p('V3Title', main_title)
    add_p('V3Subtitle', subtitle)
    add_p('V3AbstractHeading', '摘  要')
    for line in cn.splitlines():
        if line.strip():
            if line.strip().startswith('**关键词'):
                add(paragraph(source_elements[27], line.strip()))
            else:
                add_p('V3Body', line.strip())
    add(deepcopy(source_elements[28]))  # Original native page-break component.
    add(paragraph(source_elements[29], 'Reinforcement Learning-driven ECG Analysis Agents'))
    add(paragraph(source_elements[30], 'Adaptive Evidence Acquisition and Decision Policies'))
    add(paragraph(source_elements[31], 'Abstract'))
    for line in en.splitlines():
        if line.strip():
            if line.strip().startswith('**Key words'):
                add(paragraph(source_elements[35], line.strip()))
            else:
                add_p('V3English', line.strip())
    add(deepcopy(source_elements[36]))
    add_p('V3TOCHeading', '目  录')
    toc = paragraph(source_elements[38], '')
    for child in list(toc):
        if child.tag != tag('pPr'):
            toc.remove(child)
    instruction = next(x for x in E.fromstring(original['word/document.xml']).xpath('.//w:instrText/text()', namespaces=NS) if 'TOC ' in x)
    for kind, value in [('begin', None), (None, instruction), ('separate', None)]:
        run = E.SubElement(toc, tag('r'))
        field = E.SubElement(run, tag('fldChar') if kind else tag('instrText'))
        if kind:
            field.set(tag('fldCharType'), kind)
        else:
            field.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
            field.text = value
    run = E.SubElement(toc, tag('r')); E.SubElement(run, tag('t')).text = '目录由Word更新'
    run = E.SubElement(toc, tag('r')); E.SubElement(run, tag('fldChar')).set(tag('fldCharType'), 'end')
    add(toc)
    add(deepcopy(source_elements[96]))  # Original front-matter section, Roman page numbers.

    def add_table(rows):
        cols = len(rows[0])
        source = table_patterns.get(cols, table_patterns[min(table_patterns, key=lambda n: abs(n - cols))])
        table = deepcopy(source)
        source_rows = table.findall('w:tr', NS)
        header, normal, final_row = source_rows[0], source_rows[1], source_rows[-1]
        grid = table.find('w:tblGrid', NS)
        widths = [int(x.get(tag('w'))) for x in grid]
        total = sum(widths)
        if len(widths) != cols:
            widths = [total // cols] * cols
            widths[-1] += total - sum(widths)
            for el in list(grid):
                grid.remove(el)
            for width in widths:
                E.SubElement(grid, tag('gridCol')).set(tag('w'), str(width))
        for row in source_rows:
            table.remove(row)
        for index, values in enumerate(rows):
            row = deepcopy(header if index == 0 else final_row if index == len(rows) - 1 else normal)
            cells = row.findall('w:tc', NS)
            while len(cells) > cols:
                row.remove(cells.pop())
            while len(cells) < cols:
                cell = deepcopy(cells[-1]); row.append(cell); cells.append(cell)
            for col, (cell, value) in enumerate(zip(cells, values)):
                pattern = deepcopy(cell.find('w:p', NS))
                for el in list(cell):
                    if el.tag != tag('tcPr'):
                        cell.remove(el)
                cell.find('w:tcPr/w:tcW', NS).set(tag('w'), str(widths[col]))
                cell.append(paragraph(pattern, value))
            table.append(row)
        add(table)

    lines = text.split('<!--TOC-->', 1)[1].splitlines()
    ref_mode = False
    i = 0
    while i < len(lines):
        line = lines[i].strip(); i += 1
        if not line:
            continue
        if line.startswith('## '):
            title = clean(line[3:]); add_p('V3Chapter', title)
            ref_mode = title == '参考文献'
            continue
        if line.startswith('### '):
            add_p('V3Heading2', line[4:]); continue
        if line.startswith('#### '):
            add_p('V3Heading3', line[5:]); continue
        if line.startswith('|'):
            block = [line]
            while i < len(lines) and lines[i].strip().startswith('|'):
                block.append(lines[i].strip()); i += 1
            rows = [[v.strip() for v in item.strip('|').split('|')] for item in block if not re.fullmatch(r'[\s|:\-]+', item)]
            add_table(rows); continue
        image = re.fullmatch(r'!\[([^\]]+)\]\(([^)]+)\)', line)
        if image:
            path = (SOURCE.parent / image[2]).resolve()
            with Image.open(path) as im:
                width = min(6.35, 5.6 * im.width / im.height)
            p = document.add_paragraph()
            ppr = patterns['V3Figure'].find('w:pPr', NS)
            if ppr is not None:
                p._p.insert(0, deepcopy(ppr))
            p.add_run().add_picture(str(path), width=Inches(width))
            add_p('V3FigureCaption', image[1]); continue
        if re.match(r'^表\d+-\d+\s', line):
            add_p('V3TableCaption', line); continue
        add_p('V3Reference' if ref_mode else 'V3Body', line)

    buffer = BytesIO(); document.save(buffer)
    generated = package(buffer)
    parts = dict(original)
    parts['word/document.xml'] = generated['word/document.xml']
    old_rels = E.fromstring(original['word/_rels/document.xml.rels'])
    new_rels = E.fromstring(generated['word/_rels/document.xml.rels'])
    existing = {x.get('Id') for x in old_rels}
    image_number = 0
    for relation in new_rels:
        if relation.get('Id') not in existing:
            if not relation.get('Type', '').endswith('/image'):
                raise ValueError('Unexpected new template relationship: ' + relation.get('Type', ''))
            image_number += 1
            source_name = posixpath.normpath('word/' + relation.get('Target'))
            unique_name = f'word/media/v7_course_{image_number:02d}' + Path(source_name).suffix
            assert unique_name not in original
            parts[unique_name] = generated[source_name]
            retained = deepcopy(relation)
            retained.set('Target', unique_name.removeprefix('word/'))
            old_rels.append(retained)
    parts['word/_rels/document.xml.rels'] = xml_bytes(old_rels)
    for name, data in generated.items():
        if name not in parts:
            if not name.startswith('word/media/'):
                raise ValueError('Unexpected package addition: ' + name)
            # New images have already been imported under collision-free names.
    # Preserve native header formatting and relationships, changing only the old title text.
    changed_headers = []
    for name in list(parts):
        if name.startswith('word/header') and name.endswith('.xml'):
            tree = E.fromstring(parts[name])
            slots = [x for x in tree.iter() if x.tag in (tag('t'), tag('instrText'))
                     and '心拍分类与可视化系统设计' in (x.text or '')]
            if slots:
                for slot in slots:
                    slot.text = slot.text.replace('心拍分类与可视化系统设计', main_title)
                parts[name] = xml_bytes(tree); changed_headers.append(name)
    # Content type defaults already include PNG in V6; verify instead of rewriting unrelated declarations.
    if b'Extension="png"' not in original['[Content_Types].xml']:
        raise ValueError('Reference needs an explicit PNG content type before this build can proceed.')
    core = E.fromstring(parts['docProps/core.xml'])
    title = core.find('{http://purl.org/dc/elements/1.1/}title')
    if title is not None:
        title.text = main_title + subtitle
    parts['docProps/core.xml'] = xml_bytes(core)
    allowed = {'word/document.xml', 'word/_rels/document.xml.rels', 'docProps/core.xml', *changed_headers}
    preserved = [name for name in original if name not in allowed]
    assert all(parts[name] == original[name] for name in preserved)
    save_package(OUTPUT, parts)
    save_package(QA / 'before_word_refresh.docx', parts)
    report = {'reference': str(REFERENCE.relative_to(ROOT)), 'reference_sha256': REFERENCE_SHA,
              'preserved_original_parts': {name: sha(original[name]) for name in preserved},
              'allowed_modified_parts': sorted(allowed), 'new_parts': sorted(set(parts) - set(original)),
              'source_sha256': sha(SOURCE.read_bytes()), 'template_styles_unchanged': True,
              'sections': 3, 'body_font': 'V6 V3Body, Songti Chinese / Times New Roman, 12 pt',
              'built_docx_sha256': sha(OUTPUT.read_bytes())}
    (QA / 'package_preservation.json').write_bytes((json.dumps(report, ensure_ascii=False, indent=2) + '\n').encode())
    print(json.dumps({'output': str(OUTPUT), 'preserved_parts': len(preserved), 'new_image_parts': len(report['new_parts'])}, ensure_ascii=False))


def merge_refreshed(refreshed):
    base = package(QA / 'before_word_refresh.docx')
    word = package(refreshed)
    root = E.fromstring(word['word/document.xml'])
    rel_ns = {'p': 'http://schemas.openxmlformats.org/package/2006/relationships'}
    base_rels = {x.get('Id'): (x.get('Type'), x.get('Target'), x.get('TargetMode')) for x in E.fromstring(base['word/_rels/document.xml.rels'])}
    word_rels = {x.get('Id'): (x.get('Type'), x.get('Target'), x.get('TargetMode')) for x in E.fromstring(word['word/_rels/document.xml.rels'])}
    def meaning(entry, archive):
        kind, target, mode = entry
        if mode != 'External' and kind.rsplit('/', 1)[-1] in ('image', 'oleObject', 'package'):
            part = posixpath.normpath('word/' + target)
            return (kind, sha(archive[part]), mode)
        return entry

    base_meanings = {key: meaning(value, base) for key, value in base_rels.items()}
    used = set(root.xpath('//@r:id | //@r:embed | //@r:link', namespaces=NS))
    mapping = {}
    for relation_id in used:
        actual = meaning(word_rels[relation_id], word)
        candidates = [key for key, value in base_meanings.items() if value == actual]
        assert candidates, 'Word introduced an unverified relationship: ' + relation_id
        mapping[relation_id] = relation_id if relation_id in candidates else candidates[0]
    for element in root.iter():
        for attr in ('id', 'embed', 'link'):
            name = '{' + R + '}' + attr
            if name in element.attrib:
                element.set(name, mapping[element.get(name)])
    original_root = E.fromstring(base['word/document.xml'])
    refreshed_body = root.find('w:body', NS)
    original_body = original_root.find('w:body', NS)
    for element in list(refreshed_body)[:21]:
        refreshed_body.remove(element)
    for index, element in enumerate(list(original_body)[:21]):
        refreshed_body.insert(index, deepcopy(element))
    refreshed_sections = root.findall('.//w:sectPr', NS)
    original_sections = original_root.findall('.//w:sectPr', NS)
    assert len(refreshed_sections) == len(original_sections) == 3
    for current, retained in zip(refreshed_sections, original_sections):
        current.getparent().replace(current, deepcopy(retained))
    base['word/document.xml'] = xml_bytes(root)
    save_package(OUTPUT, base)
    print('Merged refreshed TOC/document XML while retaining V6 styles and opaque package parts.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--merge-refreshed', type=Path)
    args = parser.parse_args()
    if args.merge_refreshed:
        merge_refreshed(args.merge_refreshed)
    else:
        build()
