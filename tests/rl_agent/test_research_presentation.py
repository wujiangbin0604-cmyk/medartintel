"""Regression coverage for the misaligned research table and report preservation."""
from collections import Counter
from pathlib import Path
import csv
import re
import statistics

ROOT=Path(__file__).resolve().parents[2]

def test_formal_research_table_uses_nsvf_columns_and_missing_support():
    text=(ROOT/'docs/rl_agent/FINAL_RESEARCH_REPORT.md').read_text(encoding='utf-8')
    table=[line for line in text.splitlines() if line.startswith('|')]
    assert {len(line.split('|')) for line in table} == {10}
    rows=list(csv.DictReader((ROOT/'results/rl_agent/formal_summary/method_outer_seed.csv').open(encoding='utf-8-sig')))
    fusion=[r for r in rows if r['protocol']=='nsvf' and r['method']=='B04_Fusion']
    actual=statistics.mean(float(r['macro_f1']) for r in fusion)
    shown=next(line for line in table if line.startswith('|Fusion|')).split('|')[2]
    assert shown.startswith(f'{actual:.4f} ±')
    cvar=[r for r in rows if r['protocol']=='nsvf' and r['method']=='M_cvar_qr_dqn']
    valid=[r for r in cvar if r['macro_f1'] and r['macro_f1'].lower()!='nan']
    assert len(cvar)==25 and len(valid)==1
    assert '1/25有效' in text

def test_research_report_structure_preserves_all_numeric_evidence():
    from research_extensions.rhythm_fusion.src.report import research_sections
    source=(ROOT/'research_extensions/INNOVATION_REPORT.md').read_text(encoding='utf-8')
    report=research_sections(source,'研究结论按当前患者与实验预算解释。')
    assert re.findall(r'^## (.+)$',report,re.M)==[
        'Research Objective','Data and Methods','Experimental Configuration','Results',
        'Discussion','Limitations','Conclusion','Reproducibility']
    source=re.sub(r'^## \d+\. [^\n]+\n','',source,flags=re.M)
    assert Counter(re.findall(r'\d+(?:\.\d+)?',source))==Counter(re.findall(r'\d+(?:\.\d+)?',report))

def test_packaged_report_links_resolve_from_their_actual_directory():
    for path in (ROOT/'web/docs/site_reports').glob('*.md'):
        for target in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',path.read_text(encoding='utf-8')):
            if target.startswith(('https:','http:','#')):continue
            assert (path.parent/target.split('#')[0]).exists(),(path.name,target)

def test_release_includes_readme_documents_and_rl_install_requirements():
    from deploy.ubuntu22.build_release import selected_files
    included={p.relative_to(ROOT).as_posix() for p in selected_files()}
    assert 'requirements-rl.txt' in included
    for target in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',(ROOT/'README.md').read_text(encoding='utf-8')):
        if target.startswith(('https:','http:','#')):continue
        assert target.split('#')[0] in included,target
