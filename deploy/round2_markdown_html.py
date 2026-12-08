from pathlib import Path
import markdown
root=Path(__file__).resolve().parents[1]
md=root/"paper"/"final"/"MedArtIntel_V7_RL_ECG_Agent_Research.md"
out=md.parent/"__round2_render.html"
body=markdown.markdown(md.read_text(encoding="utf-8"),extensions=["tables","fenced_code","toc","sane_lists"])
css="""@page{size:A4;margin:19mm 18mm 20mm 18mm}
html{font-family:'Microsoft YaHei','Noto Sans CJK SC',Arial,sans-serif;color:#172033}
body{font-size:10.5pt;line-height:1.52}
h1{color:#172033;font-size:23pt;line-height:1.25;border-bottom:2px solid #2563EB;padding-bottom:7pt}
h2{color:#174EA6;font-size:16pt;margin-top:20pt;page-break-after:avoid}
h3{color:#2563EB;font-size:12.5pt;page-break-after:avoid}
p{text-align:justify;margin:5pt 0 8pt}
table{border-collapse:collapse;width:100%;font-size:8.2pt;page-break-inside:auto;margin:8pt 0 12pt}
thead{display:table-header-group}tr{page-break-inside:avoid}
th,td{border:1px solid #CBD5E1;padding:4px 5px;vertical-align:top}
th{background:#E8F0FA;color:#172033}
img{display:block;max-width:100%;max-height:210mm;margin:8pt auto 3pt;object-fit:contain;page-break-inside:avoid}
li{margin:3pt 0}a{color:#2563EB}"""
out.write_text("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><title>基于深度强化学习的心电分析智能体自适应证据获取与决策策略研究</title><style>"+css+"</style></head><body>"+body+"</body></html>",encoding="utf-8")
print(out)


