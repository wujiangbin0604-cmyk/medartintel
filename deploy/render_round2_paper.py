from pathlib import Path
import argparse
import re
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

parser=argparse.ArgumentParser(description="Build the V7 paper from its Markdown source.")
parser.add_argument("--docx-only", action="store_true", help="Build Word without the optional Markdown/HTML dependency.")
args=parser.parse_args()

root=Path(__file__).resolve().parents[1]
md_path=root/"paper"/"final"/"MedArtIntel_V7_RL_ECG_Agent_Research.md"
docx_path=md_path.with_suffix(".docx")
html_path=root/"paper"/"final"/"__round2_render.html"
text=md_path.read_text(encoding="utf-8")
lines=text.splitlines()

doc=Document()
sec=doc.sections[0]
sec.top_margin=Inches(.72); sec.bottom_margin=Inches(.72)
sec.left_margin=Inches(.78); sec.right_margin=Inches(.78)
styles=doc.styles
for name in ("Normal","Title","Subtitle","Heading 1","Heading 2","Heading 3"):
    st=styles[name]
    st.font.name="Microsoft YaHei"
    st._element.rPr.rFonts.set(qn("w:eastAsia"),"Microsoft YaHei")
styles["Normal"].font.size=Pt(10.5)
styles["Normal"].paragraph_format.space_after=Pt(5)
styles["Normal"].paragraph_format.line_spacing=1.18
styles["Title"].font.size=Pt(22)
styles["Title"].font.bold=True
styles["Title"].font.color.rgb=RGBColor(23,32,51)
for n in ("Heading 1","Heading 2","Heading 3"):
    styles[n].font.color.rgb=RGBColor(37,99,235)
header=sec.header.paragraphs[0]
header.text="MedArtIntel V7 · RL-ECG Agent · Round2"
header.alignment=WD_ALIGN_PARAGRAPH.RIGHT
header.runs[0].font.size=Pt(8)
header.runs[0].font.color.rgb=RGBColor(100,116,139)
footer=sec.footer.paragraphs[0]
footer.alignment=WD_ALIGN_PARAGRAPH.CENTER
run=footer.add_run("研究稿 · 页 ")
run.font.size=Pt(8)
fld=OxmlElement("w:fldSimple"); fld.set(qn("w:instr"),"PAGE"); footer._p.append(fld)

def shade(cell,color):
    tcPr=cell._tc.get_or_add_tcPr()
    shd=OxmlElement("w:shd");shd.set(qn("w:fill"),color);tcPr.append(shd)
def repeat_header(row):
    trPr=row._tr.get_or_add_trPr()
    el=OxmlElement("w:tblHeader");el.set(qn("w:val"),"true");trPr.append(el)
def add_table(rows):
    if len(rows)<2:return
    t=doc.add_table(rows=1,cols=len(rows[0]))
    t.alignment=WD_TABLE_ALIGNMENT.CENTER
    t.style="Light Shading Accent 1"
    repeat_header(t.rows[0])
    for i,value in enumerate(rows[0]):
        c=t.rows[0].cells[i];c.text=value.strip();shade(c,"DCE8F7")
        for p in c.paragraphs:
            p.paragraph_format.keep_with_next=True
            for r in p.runs:r.bold=True;r.font.size=Pt(8)
    for row in rows[1:]:
        cells=t.add_row().cells
        for i,value in enumerate(row[:len(rows[0])]):
            cells[i].text=value.strip();cells[i].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for p in cells[i].paragraphs:
                for r in p.runs:r.font.size=Pt(8)
    doc.add_paragraph()
def parse_table(block):
    parsed=[]
    for line in block:
        cells=[x.strip() for x in line.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?",x.replace(" ","")) for x in cells):continue
        parsed.append(cells)
    return parsed
def clean_inline(s):
    s=s.replace("**","").replace("__","")
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)",r"\1",s).strip()

i=0
first_title=True
while i<len(lines):
    line=lines[i].strip()
    if not line:i+=1;continue
    if line.startswith("|"):
        block=[]
        while i<len(lines) and lines[i].strip().startswith("|"):
            block.append(lines[i].strip());i+=1
        add_table(parse_table(block));continue
    im=re.fullmatch(r"!\[([^\]]*)\]\(([^)]+)\)",line)
    if im:
        alt,src=im.groups();image_path=(md_path.parent/src).resolve()
        if image_path.is_file():
            p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(str(image_path),width=Inches(6.15))
            if alt:
                cp=doc.add_paragraph(alt);cp.alignment=WD_ALIGN_PARAGRAPH.CENTER
                for r in cp.runs:r.italic=True;r.font.size=Pt(9)
        else:
            p=doc.add_paragraph("[图像待补："+alt+"]");p.alignment=WD_ALIGN_PARAGRAPH.CENTER
        i+=1;continue
    if line.startswith("# "):
        p=doc.add_paragraph(style="Title" if first_title else "Heading 1")
        p.add_run(clean_inline(line[2:]));first_title=False;i+=1;continue
    if line.startswith("## "):doc.add_heading(clean_inline(line[3:]),level=1);i+=1;continue
    if line.startswith("### "):doc.add_heading(clean_inline(line[4:]),level=2);i+=1;continue
    if line.startswith("#### "):doc.add_heading(clean_inline(line[5:]),level=3);i+=1;continue
    if re.match(r"^\d+\.\s+",line):
        p=doc.add_paragraph(style="List Number");p.add_run(clean_inline(re.sub(r"^\d+\.\s+","",line)));i+=1;continue
    if line.startswith("- ") or line.startswith("* "):
        p=doc.add_paragraph(style="List Bullet");p.add_run(clean_inline(line[2:]));i+=1;continue
    p=doc.add_paragraph(clean_inline(line));i+=1

doc.core_properties.title="基于深度强化学习的心电分析智能体自适应证据获取与决策策略研究"
doc.core_properties.subject="MedArtIntel V7 Round2 research"
doc.core_properties.author="MedArtIntel V7 Research"
doc.save(docx_path)

if args.docx_only:
    print(str(docx_path))
    raise SystemExit(0)

import markdown
body=markdown.markdown(text,extensions=["tables","fenced_code","toc","sane_lists"])
css=r"""
@page { size: A4; margin: 19mm 18mm 20mm 18mm; }
html { font-family: "Microsoft YaHei","Noto Sans CJK SC",Arial,sans-serif; color:#172033; }
body { font-size: 10.5pt; line-height:1.52; }
h1 { color:#172033; font-size:23pt; line-height:1.25; border-bottom:2px solid #2563EB; padding-bottom:7pt; }
h2 { color:#174EA6; font-size:16pt; margin-top:20pt; page-break-after:avoid; }
h3 { color:#2563EB; font-size:12.5pt; page-break-after:avoid; }
p { text-align:justify; margin:5pt 0 8pt; }
table { border-collapse:collapse; width:100%; font-size:8.2pt; page-break-inside:auto; margin:8pt 0 12pt; }
thead { display:table-header-group; }
tr { page-break-inside:avoid; }
th,td { border:1px solid #CBD5E1; padding:4px 5px; vertical-align:top; }
th { background:#E8F0FA; color:#172033; }
img { display:block; max-width:100%; max-height:210mm; margin:8pt auto 3pt; object-fit:contain; page-break-inside:avoid; }
li { margin:3pt 0; }
a { color:#2563EB; }
"""
html_path.write_text("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><style>"+css+"</style></head><body>"+body+"</body></html>",encoding="utf-8")
print(str(docx_path));print(str(html_path))

