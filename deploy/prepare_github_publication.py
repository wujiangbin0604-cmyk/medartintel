"""Prepare an explicit GitHub publication allowlist, preserving private and historical local state."""
import hashlib
import json
import subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'.test_tmp/github_publish'
OUT.mkdir(parents=True,exist_ok=True)

def main():
    paths=set()
    def add(name):
        path=ROOT/name
        if path.is_file():paths.add(path)
    def folder(name,predicate=lambda p:True):
        for p in (ROOT/name).rglob('*'):
            if p.is_file() and predicate(p):paths.add(p)
    for name in ['AGENTS.md','README.md','.env.example','requirements.txt','requirements-lock.txt',
        'deploy/build_v7_release.py','deploy/apply_v7_update.py','deploy/build_round2_docs.py',
        'deploy/render_round2_paper.py','deploy/round2_markdown_html.py','deploy/round2_html_to_pdf.cjs',
        'deploy/prepare_github_publication.py','deploy/ubuntu22/Dockerfile','deploy/ubuntu22/requirements-runtime.txt',
        'web/frontend/.umirc.ts','web/frontend/src/layouts/MedicalLayout.tsx',
        'web/backend/rl_agent.py','web/frontend/src/pages/agent/index.tsx',
        'web/frontend/src/pages/agent/AgentExtras.tsx','tests/rl_agent/test_environment.py',
        'web/frontend/playwright.v7.config.ts','web/frontend/playwright.agent-v3.config.ts',
        'web/frontend/playwright.api-rerun.config.ts','web/frontend/tests/round2-routes.spec.ts',
        'web/frontend/tests/agent-v3.spec.ts','web/frontend/src/types/agentContracts.ts']:
        add(name)
    for name in ['src/rl_agent/deployment','src/rl_agent/experiments']:
        folder(name,lambda p:p.suffix=='.py')
    folder('tests/agent',lambda p:p.suffix=='.py')
    folder('configs/agent_v3')
    folder('docs/rl_agent',lambda p:p.suffix=='.md')
    for name in ['AGENT_DEVELOPMENT_RULES.md','ERROR_KNOWLEDGE_BASE.md','ERROR_FIX_HISTORY.md',
                 'REGRESSION_TEST_MATRIX.md','GPT_DS_API_BENCHMARK.md','PUBLICATION_ACCEPTANCE.json',
                 'V3_DEPLOYMENT.md']:
        add('docs/engineering/'+name)
    for name in ['MedArtIntel_V7_RL_ECG_Agent_Research.md','MedArtIntel_V7_RL_ECG_Agent_Research.docx',
                 'MedArtIntel_V7_RL_ECG_Agent_Research.pdf']:
        add('paper/final/'+name)
    add('paper/draft/MedArtIntel_V7_RL_ECG_Agent_Round2.md')
    folder('paper/references',lambda p:p.suffix in ('.md','.bib','.json'))
    folder('figures/rl_agent',lambda p:p.suffix in ('.png','.svg','.csv','.json'))
    for name in ['formal_summary','data_audit','patient_splits','analysis','publication']:
        folder('results/rl_agent/'+name,lambda p:p.suffix in ('.json','.csv'))
    for name in ['final_research_summary.csv','strategy_knowledge_summary.csv','experiment_completion_matrix.csv',
                 'figure_manifest_v2.csv','figure_manifest.csv','method_summary.csv','representative_cases.json','policy_knowledge_summary.csv']:
        add('results/rl_agent/'+name)
    folder('results/rl_agent/cache')
    folder('results/rl_agent/baselines',lambda p:p.suffix in ('.joblib','.json'))
    for run in (ROOT/'results/rl_agent/runs').iterdir():
        result=run/'result.json'
        if not result.is_file() or json.loads(result.read_text(encoding='utf-8')).get('status')!='Completed':continue
        for name in ['best.pt','result.json','protocol.json','history.json']:add((run/name).relative_to(ROOT))
    for protocol in ('nsv','nsvf'):
        for fold in range(5):
            base=ROOT/'results/rl_agent/nested_v2'/protocol/f'fold{fold}'
            folder(base.relative_to(ROOT)/'base',lambda p:p.suffix in ('.pt','.joblib','.json'))
            folder(base.relative_to(ROOT)/'cache',lambda p:p.suffix in ('.json','.npz'))
            for name in ['budget_selection.json','summary.json']:add((base/name).relative_to(ROOT))
            for run in (base/'runs').iterdir():
                result=run/'result.json'
                if not result.is_file() or json.loads(result.read_text(encoding='utf-8')).get('status')!='Completed':continue
                for name in ['best.pt','result.json','protocol.json','history.json']:add((run/name).relative_to(ROOT))
    for suite in (ROOT/'results/rl_agent').glob('suite_*'):
        for p in suite.rglob('*.json'):
            if p.name in ('summary.json','metrics.json','trajectories.json','history.json','predictions.json'):
                paths.add(p)
    for name in ['manifest.json','extended_manifest.json','status.json','registered_dispatch.json']:
        add('experiments/rl_agent/'+name)
    # Current production dist replaces obsolete chunks, not the tracked .umi build cache.
    folder('web/frontend/dist')
    tracked=set(subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split(chr(0)))
    deletions=sorted(p for p in tracked if p.startswith('web/frontend/dist/') and not (ROOT/p).is_file())
    secrets=[]
    for env in (ROOT/'.env',ROOT/'.env.jojocode'):
        for line in env.read_text(encoding='utf-8-sig').splitlines():
            if 'API_KEY=' in line:
                value=line.split('=',1)[1].strip()
                if value:secrets.append(value.encode())
    rows=[]
    for p in sorted(paths):
        rel=p.relative_to(ROOT).as_posix()
        if p.name.startswith('.env') and p.name!='.env.example':raise RuntimeError('Private config '+rel)
        if any(part in ('.git','.venv','node_modules','__pycache__','.umi-production') for part in p.parts):raise RuntimeError('Excluded path '+rel)
        data=p.read_bytes()
        if any(s in data for s in secrets):raise RuntimeError('Credential leak '+rel)
        if len(data)>95_000_000:raise RuntimeError('Oversized Git blob '+rel)
        rows.append({'path':rel,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()})
    # Preserve original deployment metadata while refreshing current source/dist/artifact hashes.
    manifest_path=ROOT/'deploy/ubuntu22/bundle_manifest.json'
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    existing={r['path']:r for r in manifest['files']}
    allowed=tracked|{row['path'] for row in rows}
    existing={k:v for k,v in existing.items() if (ROOT/k).is_file() and k in allowed}
    for row in rows:
        if row['path']!='deploy/ubuntu22/bundle_manifest.json':existing[row['path']]=row
    for name,row in list(existing.items()):
        data=(ROOT/name).read_bytes();existing[name]={**row,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
    manifest['files']=[existing[k] for k in sorted(existing)]
    assert all(row['path'] in allowed for row in manifest['files']), 'Deployment manifest escaped publication allowlist'
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    rows.append({'path':'deploy/ubuntu22/bundle_manifest.json','bytes':manifest_path.stat().st_size,'sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest()})
    result={'paths':[r['path'] for r in rows]+deletions,'files':rows,'deletions':deletions,
       'base_local_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
       'remote_base':'871f1eee0225538648732bbd18ead2d68ce6c2cf',
       'scope':'V7 source, required deployment assets, selected frozen policies, summaries, papers and 47 figures; raw private API logs and giant training recovery caches stay local.'}
    (OUT/'paths.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'files':len(rows),'deletions':len(deletions),'raw_MB':round(sum(r['bytes'] for r in rows)/1e6,2),
        'largest_MB':round(max(r['bytes'] for r in rows)/1e6,2),'private_configs_included':False},indent=2))

if __name__=='__main__':main()

