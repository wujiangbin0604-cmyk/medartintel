from __future__ import annotations
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'research_extensions/experience'
SCHEMA_VERSION = 'experience-v1'


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')
    os.replace(temp, path)


def read(path, default=None):
    return json.loads(Path(path).read_text(encoding='utf-8')) if Path(path).exists() else default


def journal(path, event):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with Path(path).open('a', encoding='utf-8') as f:
        f.write(json.dumps({'time_unix': time.time(), **event}, ensure_ascii=False, allow_nan=False) + '\n')


def jsonl(path):
    if not Path(path).exists():
        return []
    return [json.loads(line) for line in Path(path).read_text(encoding='utf-8').splitlines() if line.strip()]


def provenance():
    return {'schema_version': SCHEMA_VERSION,
            'git_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
            'code_sha256': {p.name: digest(p) for p in sorted(BASE.glob('*.py'))},
            'time_unix': time.time()}


def evaluation_rows(base):
    """Include a provenance-checked supplementary control without rewriting its original lock."""
    base=Path(base);rows=read(base/'evaluation.json',[])
    profile=read(base/'config.json',{}).get('profile')
    if not profile:return rows
    mirror=ROOT/'results/experience'/profile
    meta=read(mirror/'supplement_provenance.json',{})
    expected=meta.get('original_evaluation_lock_sha256')
    lock=base/'evaluation_lock.json'
    valid=expected and lock.is_file() and digest(lock)==expected
    if not valid:return rows
    extra=read(mirror/'evaluation_supplement.json',[])
    replaced={r['group'] for r in extra}
    return [r for r in rows if r['group'] not in replaced]+extra
