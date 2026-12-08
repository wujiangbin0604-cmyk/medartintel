"""Apply a locally reviewed V7 ZIP to an existing V6 installation, backing up replaced files."""
import argparse
import hashlib
import json
from pathlib import Path,PurePosixPath
import shutil
from uuid import uuid4
import zipfile


def apply(archive_path,target):
    target=Path(target).resolve()
    if not (target/'web/backend/app.py').is_file() or not (target/'data/mitdb').is_dir():
        raise ValueError('Target must be an existing V6 project with raw data')
    with zipfile.ZipFile(archive_path) as archive:
        manifest=json.loads(archive.read('ecg-ai/V7_DELIVERY_MANIFEST.json'))
        prepared=[]
        for row in manifest['files']:
            rel=PurePosixPath(row['path'])
            if rel.is_absolute() or '..' in rel.parts or any(':' in p or '\\' in p for p in rel.parts):raise ValueError('Invalid path')
            if rel.name=='.env' or 'runtime' in rel.parts or rel.suffix in ('.sqlite3','.key','.pem'):raise ValueError('Private/runtime state forbidden')
            path=(target/Path(*rel.parts)).resolve()
            if not path.is_relative_to(target):raise ValueError('Path escapes target')
            payload=archive.read('ecg-ai/'+row['path'])
            if hashlib.sha256(payload).hexdigest()!=row['sha256']:raise ValueError('Payload hash mismatch')
            prepared.append((path,payload))
        backup=target/('.v7-backup-'+uuid4().hex)
        for path,payload in prepared:
            if path.exists():
                old=backup/path.relative_to(target);old.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,old)
            path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(payload)
    print('Applied; backup:',backup)
    print('Install requirements-rl.txt and restart the single-worker application. See docs/rl_agent/DEPLOYMENT_GUIDE.md')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--archive',type=Path,required=True);parser.add_argument('--target',type=Path,required=True)
    args=parser.parse_args();apply(args.archive,args.target)
