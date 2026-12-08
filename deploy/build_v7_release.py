"""Strict V7 delivery snapshots; excludes private state and interrupted runs."""
import argparse
import hashlib
import json
import stat
import subprocess
import zipfile
from pathlib import Path
from src.rl_agent.common import ROOT,read,sha256,write


def selected(update=False):
    tracked=set(subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode('utf-8').split('\0'))
    folders=['src','configs','checkpoints','data','research_extensions','results','reports','figures','experiments','web/backend',
             'web/frontend/src','web/frontend/public','web/frontend/dist','web/frontend/scripts','web/frontend/tests','web/docs','deploy','tests','docs','paper']
    paths=set()
    exclude={'.git','.venv','node_modules','__pycache__','.umi','.umi-production','runtime','browser-artifacts','tasks','logs','tensorboard_from_history'}
    for folder in folders:
        if update and folder=='data':continue
        for path in (ROOT/folder).rglob('*'):
            if not path.is_file() or set(path.parts)&exclude or path.name.endswith('.tmp') or path.suffix in ('.pyc','.sqlite3','.sqlite3-wal','.sqlite3-shm','.log','.pem','.key'):continue
            rel=path.relative_to(ROOT).as_posix()
            if path.name.startswith('.env'):continue
            if rel.startswith('results/') and path.suffix.lower() in ('.npz','.gz') and not rel.startswith('results/rl_agent/cache/'):
                continue
            if rel.startswith('results/') and path.suffix.lower()=='.pt' and (path.name in ('resume.pt','last.pt') or path.name.startswith('step_')):
                continue
            final_paper={'paper/final/MedArtIntel_V7_RL_ECG_Agent_Research.md','paper/final/MedArtIntel_V7_RL_ECG_Agent_Research.docx','paper/final/MedArtIntel_V7_RL_ECG_Agent_Research.pdf'}
            if rel.startswith('paper/') and rel not in tracked and not rel.startswith(('paper/draft/MedArtIntel_V7','paper/references/')) and rel not in final_paper:continue
            if 'runs' in path.parts and 'rl_agent' in path.parts:
                parts=path.relative_to(ROOT).parts
                run_index=parts.index('runs')
                run=ROOT.joinpath(*parts[:run_index+2])
                if not (run/'result.json').is_file() or read(run/'result.json')['status']!='Completed':continue
                if update and (path.name=='resume.pt' or path.name.startswith('step_')):continue
            if update and rel.startswith('research_extensions/') and path.suffix=='.npz':continue
            paths.add(path)
    for p in ROOT.iterdir():
        if p.is_file() and p.suffix in ('.md','.txt','.json','.yaml','.ps1','.sh') and not p.name.startswith('.env'):
            paths.add(p)
    paths.add(ROOT/'.env.example');paths.add(ROOT/'.dockerignore')
    paths.add(ROOT/'.gitignore');paths.add(ROOT/'.gitattributes')
    paths.update(p for p in (ROOT/'web/frontend').iterdir() if p.is_file() and p.suffix in ('.json','.ts'))
    return sorted(paths,key=lambda p:p.relative_to(ROOT).as_posix())


def build(output,update=False):
    if output.exists():raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    files=selected(update);entries=[]
    with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED,compresslevel=5,allowZip64=True) as archive:
        for p in files:
            rel=p.relative_to(ROOT).as_posix()
            data=p.read_bytes()
            if p.suffix=='.sh':data=data.replace(b'\r\n',b'\n')
            digest=hashlib.sha256(data).hexdigest()
            entries.append({'path':rel,'bytes':len(data),'sha256':digest})
            info=zipfile.ZipInfo('ecg-ai/'+rel,(2026,12,8,0,0,0));info.create_system=3
            info.external_attr=(stat.S_IFREG|(0o755 if p.suffix=='.sh' else 0o644))<<16;info.compress_type=zipfile.ZIP_DEFLATED
            archive.writestr(info,data)
        manifest={'version':'MedArtIntel V7 round-two research','scope':'See docs/rl_agent/FINAL_ACCEPTANCE_V2.md for gate-by-gate evidence and limitations',
                  'base':'V6 required' if update else 'full V6 plus V7',
                  'date_Asia_Shanghai':'2026-12-08','files':entries,'excludes':['private env','game/session databases','virtualenv','node_modules','interrupted runs','resumable/last/step checkpoint snapshots','recomputable per-sample NPZ/GZIP result caches except canonical RL evidence cache']}
        archive.writestr('ecg-ai/V7_DELIVERY_MANIFEST.json',json.dumps(manifest,ensure_ascii=False,indent=2).encode('utf-8'))
    with zipfile.ZipFile(output) as archive:
        assert archive.testzip() is None
        for row in entries:assert hashlib.sha256(archive.read('ecg-ai/'+row['path'])).hexdigest()==row['sha256']
    digest=sha256(output)
    output.with_suffix('.zip.sha256').write_text(digest+'  '+output.name+'\n',encoding='ascii')
    return {'path':str(output),'bytes':output.stat().st_size,'files':len(entries),'sha256':digest,'crc_and_payload_hashes_verified':True}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',type=Path,default=ROOT/'releases/v7');a=p.parse_args()
    results=[]
    for name,update in [('MedArtIntel_V7_RL_ECG_Agent_Full.zip',False),('MedArtIntel_V7_RL_ECG_Agent_Server_Update.zip',True)]:
        result=build(a.output/name,update);results.append(result);print(result,flush=True)
    write(a.output/'delivery.json',results)
