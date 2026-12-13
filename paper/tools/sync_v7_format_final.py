"""Synchronize reviewed papers and audit artifacts; never include research task caches."""
from pathlib import Path
import json,hashlib,shutil,re
ROOT=Path(__file__).resolve().parents[2];V=ROOT/'paper/v7_format_final'
REPO=Path('D:/ECG-Experience-Runs/github_main_f7e38a9_20261210');DELIVERY=Path('D:/ECG-Experience-Runs/delivery_v7_format_20261213')
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
v=json.loads((V/'VALIDATION.json').read_text(encoding='utf-8'));assert v['status']=='PASS' and v['visual_review_status']=='PASS'
baseline=json.loads((V/'BASELINE.json').read_text(encoding='utf-8'));assert all(sha(x['path'])==x['sha256'] for x in baseline['originals'])
old=json.loads((ROOT/'paper/v7/DELIVERY_MANIFEST.json').read_text(encoding='utf-8'))
files={x['path'] for x in old['repository_files_synced']}
files.update(['paper/final/ECG_AI_综合科研版V7_格式终稿.docx','paper/final/ECG_AI_综合科研版V7_格式终稿.pdf','paper/draft/ECG_AI_综合科研版V7_格式终稿.md','docs/engineering/PAPER_V7_FORMAT_VERIFICATION_20261213.md'])
files.update('paper/tools/'+s for s in ['format_v7_final.py','check_v7_format_final.py','report_v7_format_final.py','sync_v7_format_final.py','v7_format_sources.py','inspect_v7_format_word.ps1'])
for p in V.iterdir():
 if p.is_file() and p.suffix in ['.json','.csv','.md'] and p.name not in ['PRIMARY_SOURCE_RECORDS.json','DELIVERY_MANIFEST.json','PUBLIC_FILE_LIST.json']:files.add(p.relative_to(ROOT).as_posix())
assert not any('results/rl_agent/tasks' in p or p.endswith('sutton2018.pdf') for p in files)
hashes=[]
for rel in sorted(files):
 p=ROOT/rel;assert p.is_file(),p
 if p.suffix in ['.md','.json','.csv','.py','.ps1']:
  assert not re.search(r'sk-[A-Za-z0-9]{20,}',p.read_text(encoding='utf-8-sig')),('Potential credential',rel)
 for root in [REPO,DELIVERY]:
  dest=(root/rel).resolve();assert dest.is_relative_to(root.resolve());dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest);assert sha(dest)==sha(p)
 hashes.append({'path':rel,'sha256':sha(p),'bytes':p.stat().st_size})
for rel in ['paper/final/ECG_AI_课程论文_完整研究版V6.docx','paper/final/ECG_AI_课程论文_完整研究版V6.pdf']:
 p=ROOT/rel;dest=DELIVERY/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,dest);assert sha(dest)==sha(p)
manifest_path=REPO/'deploy/ubuntu22/bundle_manifest.json';raw=manifest_path.read_bytes();manifest=json.loads(raw);existing={r['path']:r for r in manifest['files']};before=set(existing)
for x in hashes:existing[x['path']]=x
manifest['files']=[existing[k] for k in sorted(existing)]
manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\r\n' if b'\r\n' in raw else '\n')
assert before<=set(existing)
missing=[];stale=[]
for rel,r in existing.items():
 p=REPO/rel
 if not p.is_file():missing.append(rel)
 elif sha(p)!=r['sha256']:stale.append(rel)
assert not missing and not stale,(missing[:5],stale[:5])
broken=[];link_count=0
for rel in ['README.md','paper/README.md','PAPER_V7.md','paper/v7_format_final/ECG_AI_综合科研版V7_格式核验表.md']:
 p=REPO/rel
 for u in re.findall(r'!?\[[^\]]*\]\(([^)]+)\)',p.read_text(encoding='utf-8')):
  if re.match(r'^(https?://|#|mailto:)',u):continue
  link_count+=1
  if not (p.parent/u.split('#')[0]).exists():broken.append((rel,u))
assert not broken,broken
readme=ROOT/'README.md';assert 3000<=len(readme.read_text(encoding='utf-8'))<=4000
(DELIVERY/'README.md').write_text('''# ECG-AI V7格式终稿（2026年12月13日）

[Word终稿](paper/final/ECG_AI_综合科研版V7_格式终稿.docx) · [PDF终稿](paper/final/ECG_AI_综合科研版V7_格式终稿.pdf) · [57项独立格式核验表](paper/v7_format_final/ECG_AI_综合科研版V7_格式核验表.md)

已逐页核验最终86页，核对实际DOCX属性及138条目录页码。科研结果保留，新训练和收费LLM调用为0。书目核验的真实限制见独立核验表。

原[V7 Word](paper/final/ECG_AI_综合科研版V7.docx)、[PDF](paper/final/ECG_AI_综合科研版V7.pdf)及[V6 Word](paper/final/ECG_AI_课程论文_完整研究版V6.docx)、[PDF](paper/final/ECG_AI_课程论文_完整研究版V6.pdf)均保留。配套正文、图表、证据映射和复现资料随目录保存。文件完整性见DELIVERY_MANIFEST.json；未包括用于书目查询的全文PDF或原始研究任务缓存。
''',encoding='utf-8',newline='\n')
result={'status':'PASS','date':'2026-12-13','source':str(ROOT),'repository':str(REPO),'delivery':str(DELIVERY),'files':hashes,'bundle_files_verified':len(existing),'bundle_missing':missing,'bundle_stale':stale,'original_allowlist_preserved':True,'links_checked':link_count,'broken_links':broken,'original_v7_v6_unchanged':True,'github_pushed':False}
for base in [V,DELIVERY]:(base/'DELIVERY_MANIFEST.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
(V/'PUBLIC_FILE_LIST.json').write_text(json.dumps(sorted(files|{'deploy/ubuntu22/bundle_manifest.json'}),ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:x for k,x in result.items() if k!='files'},ensure_ascii=False))
