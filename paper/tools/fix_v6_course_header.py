"""Preserve the V6 original and change only inherited graduation-thesis headers."""
from pathlib import Path
from zipfile import ZipFile
import hashlib
import json
import shutil

ROOT=Path(__file__).resolve().parents[2]
POLICY=ROOT/'paper/version_policy.json'
BACKUP=ROOT/'paper/reference/v6_before_header_fix_20261210'
OLD='福州大学本科生毕业设计（论文）'
NEW='福州大学医学人工智能课程论文'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    policy=json.loads(POLICY.read_text(encoding='utf-8'))
    BACKUP.mkdir(parents=True,exist_ok=True)
    original_files=policy.get('original_backup',{}).get('files',policy['files'])
    for f in original_files:
        source=ROOT/f['path'];target=BACKUP/source.name
        if target.exists():assert sha(target)==f['sha256'],'Original backup differs'
        else:
            assert sha(source)==f['sha256']
            shutil.copyfile(source,target)
    doc=ROOT/policy['files'][0]['path']
    temporary=doc.with_suffix('.header-fix.tmp')
    modified=[]
    with ZipFile(BACKUP/doc.name) as source,ZipFile(temporary,'w') as target:
        for item in source.infolist():
            payload=source.read(item.filename)
            if item.filename.startswith('word/header') and item.filename.endswith('.xml') and OLD.encode() in payload:
                payload=payload.replace(OLD.encode(),NEW.encode());modified.append(item.filename)
            target.writestr(item,payload)
    assert set(modified)=={'word/header3.xml','word/header4.xml'},modified
    with ZipFile(BACKUP/doc.name) as original,ZipFile(temporary) as changed:
        assert changed.testzip() is None
        assert all(original.read(n)==changed.read(n) for n in original.namelist() if n not in modified)
    temporary.replace(doc)
    record={'version':'V6','backup_directory':str(BACKUP),'modified_zip_parts':modified,
            'all_other_parts_unchanged_before_word_export':True,'old_header':OLD,'new_header':NEW,
            'original_files':original_files,'patched_docx_sha256_before_word_refresh':sha(doc)}
    out=ROOT/'paper/qa/v6_header_fix_20261210';out.mkdir(parents=True,exist_ok=True)
    (out/'change.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':'header_patched','backup_preserved':True,'modified_parts':modified},ensure_ascii=False))


if __name__=='__main__':main()
