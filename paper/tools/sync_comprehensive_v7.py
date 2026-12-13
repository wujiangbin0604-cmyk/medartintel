"""Copy reviewed V7 files to the D-drive repository and standalone delivery."""
from pathlib import Path
import json,hashlib,shutil,re
ROOT=Path(__file__).resolve().parents[2];V=ROOT/'paper/v7'
REPO=Path('D:/ECG-Experience-Runs/github_main_f7e38a9_20261210')
DELIVERY=Path('D:/ECG-Experience-Runs/delivery_v7_20261212')
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def validate_target(root,relative):
    path=(root/relative).resolve();assert path.is_relative_to(root.resolve()),path
    return path
def main():
    validation=json.loads((V/'VALIDATION.json').read_text(encoding='utf-8'));assert validation['status']=='PASS'
    files={Path(p) for p in ['README.md','PAPER_V7.md','CHANGELOG.md','paper/README.md','paper/draft/ECG_AI_综合科研版V7.md','paper/final/ECG_AI_综合科研版V7.docx','paper/final/ECG_AI_综合科研版V7.pdf']}
    files.add(Path('docs/engineering/PAPER_V7_VERIFICATION_20261212.md'))
    for p in V.iterdir():
        if p.is_file() and p.suffix in ['.md','.json','.csv'] and p.name not in ['template_probe.md','DELIVERY_MANIFEST.json']:files.add(p.relative_to(ROOT))
    for sub in ['parts','source_snapshots']:
        for p in (V/sub).rglob('*'):
            if p.is_file():files.add(p.relative_to(ROOT))
    for p in (V/'reference_metadata').glob('*.json'):files.add(p.relative_to(ROOT))
    # Only include actual figure references and their reproducibility sidecars.
    for row in json.loads((V/'FIGURES.json').read_text(encoding='utf-8')):
        p=(ROOT/'paper/draft'/row['paper_file']).resolve()
        for ext in ['.png','.svg','.csv','.json']:
            side=p.with_suffix(ext)
            if side.is_file():files.add(side.relative_to(ROOT))
    for p in (V/'figures').rglob('catalog.json'):files.add(p.relative_to(ROOT))
    tools=['assemble_comprehensive_v7.py','build_comprehensive_v7.py','finalize_v7_fields.py','audit_comprehensive_v7_numbers.py','validate_comprehensive_v7.py','sync_comprehensive_v7.py','word_export.ps1','v7_word_export.ps1']
    tools += [p.name for p in (ROOT/'paper/tools').glob('v7_*.py')]
    files.update(Path('paper/tools')/n for n in tools)
    assert all((ROOT/p).is_file() for p in files)
    assert not any(p.suffix=='.pdf' and 'reference_metadata' in p.parts for p in files)
    # Check the public repository's existing local links before copying.
    broken=[];link_count=0
    for relative in ['README.md','PAPER_V7.md','paper/README.md']:
        p=ROOT/relative
        for target in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',p.read_text(encoding='utf-8')):
            if re.match(r'^(https?://|mailto:|#)',target):continue
            target=target.split('#')[0]
            candidate=(p.parent/target).resolve();rel=candidate.relative_to(ROOT)
            found=(ROOT/rel).is_file() if rel in files else (REPO/rel).exists()
            link_count+=1
            if not found:broken.append(str(rel))
    assert not broken,broken
    hashes=[]
    for relative in sorted(files):
        source=ROOT/relative;digest=sha(source)
        destination=validate_target(REPO,relative);destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination)
        if relative not in [Path('README.md'),Path('paper/README.md'),Path('CHANGELOG.md')]:
            destination=validate_target(DELIVERY,relative);destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination)
            assert sha(destination)==digest
        assert sha(REPO/relative)==digest
        hashes.append({'path':relative.as_posix(),'sha256':digest,'bytes':source.stat().st_size})
    for relative in ['paper/final/ECG_AI_课程论文_完整研究版V6.docx','paper/final/ECG_AI_课程论文_完整研究版V6.pdf']:
        source=ROOT/relative;destination=validate_target(DELIVERY,Path(relative));destination.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(source,destination)
        assert sha(source)==sha(destination)
    (DELIVERY/'README.md').write_text('''# MedArtIntel V7综合科研论文

[V7 Word](paper/final/ECG_AI_综合科研版V7.docx) · [V7 PDF](paper/final/ECG_AI_综合科研版V7.pdf) · [完整正文](paper/draft/ECG_AI_综合科研版V7.md)

页面格式沿用V6，原课程版另存：[V6 Word](paper/final/ECG_AI_课程论文_完整研究版V6.docx)、[V6 PDF](paper/final/ECG_AI_课程论文_完整研究版V6.pdf)。

[数值证据](paper/v7/EVIDENCE_MAP.json)、[核验结果](paper/v7/VALIDATION.json)、[复现说明](paper/v7/REPRODUCIBILITY.md)、[修订与内部评分](paper/v7/REVISION_SUMMARY.md)。本目录为正式稿及配套资料镜像，权威编辑来源为E盘整合工作区；每次同步按DELIVERY_MANIFEST.json检查内容哈希。完整源码与V1–V6保留在 `D:/ECG-Experience-Runs/github_main_f7e38a9_20261210`。本轮尚未推送GitHub。
''',encoding='utf-8')
    # Preserve the existing release allowlist, including all prior RL assets.
    manifest_path=REPO/'deploy/ubuntu22/bundle_manifest.json';manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    existing={row['path']:row for row in manifest['files']}
    # This derived report contains hashes of its inputs and cannot hash itself.
    existing.pop('paper/v7/DELIVERY_MANIFEST.json',None)
    old_allowlist=set(existing)
    baseline_path=V/'source_snapshots/bundle_manifest_baseline_04c7fed.json'
    baseline=json.loads(baseline_path.read_text(encoding='utf-8'))
    original_allowlist={r['path'] for r in baseline['files']}
    for row in hashes:existing[row['path']]=dict(row)
    manifest['files']=[existing[k] for k in sorted(existing)]
    assert old_allowlist<=set(existing)
    assert original_allowlist<=set(existing)
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\r\n' if b'\r\n' in baseline_path.read_bytes() else '\n')
    assert all(sha(REPO/r['path'])==r['sha256'] for r in hashes)
    frozen=json.loads((V/'FROZEN_VERSION_INVENTORY.json').read_text(encoding='utf-8'))
    assert all(sha(Path(f['root'])/f['path'])==f['sha256'] for f in frozen['files'])
    result={'status':'PASS','date':'2026-12-12','source':str(ROOT),'repository':str(REPO),'delivery':str(DELIVERY),
        'repository_files_synced':hashes,'local_links_checked':link_count,'broken_local_links':broken,'frozen_version_files_unchanged':len(frozen['files']),
        'bundle_allowlist_preserved':True,'bundle_previous_file_count':len(old_allowlist),'bundle_file_count':len(existing),
        'v6_submission_unchanged':True,'github_pushed':False}
    for base in [V,REPO/'paper/v7',DELIVERY]:
        (base/'DELIVERY_MANIFEST.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in result.items() if k!='repository_files_synced'},ensure_ascii=False))
if __name__=='__main__':main()
