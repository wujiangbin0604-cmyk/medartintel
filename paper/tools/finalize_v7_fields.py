"""Transfer Word-refreshed field caches while retaining the V6 style package."""
from pathlib import Path
from zipfile import ZipFile
from copy import deepcopy
from lxml import etree as E
import hashlib,json,argparse,posixpath
ROOT=Path(__file__).resolve().parents[2];NAME='ECG_AI_综合科研版V7'
DOC=ROOT/'paper/final'/f'{NAME}.docx';V=ROOT/'paper/v7'
W='http://schemas.openxmlformats.org/wordprocessingml/2006/main';R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
NS={'w':W,'r':R};q=lambda s:'{'+W+'}'+s
def digest(b):return hashlib.sha256(b).hexdigest()
def main(updated):
    with ZipFile(DOC) as z:base={n:z.read(n) for n in z.namelist()};infos=z.infolist()
    with ZipFile(updated) as z:word={n:z.read(n) for n in z.namelist()}
    original=E.fromstring(base['word/document.xml']);new=E.fromstring(word['word/document.xml'])
    ob=original.find('w:body',NS);nb=new.find('w:body',NS)
    sections=[deepcopy(x) for x in original.findall('.//w:sectPr',NS)]
    assert len(sections)==3 and len(new.findall('.//w:sectPr',NS))==3
    for i,x in enumerate(new.findall('.//w:sectPr',NS)):x.getparent().replace(x,deepcopy(sections[i]))
    def end_cover(body):return next(i for i,x in enumerate(body) if x.find('w:pPr/w:sectPr',NS) is not None)
    oe,ne=end_cover(ob),end_cover(nb)
    for x in list(nb)[:ne+1]:nb.remove(x)
    for i,x in enumerate(list(ob)[:oe+1]):nb.insert(i,deepcopy(x))
    a=E.fromstring(base['word/_rels/document.xml.rels']);b=E.fromstring(word['word/_rels/document.xml.rels'])
    def image_map(rels,parts):
        result={}
        for x in rels:
            if x.get('Type','').endswith('/image'):
                name=posixpath.normpath('word/'+x.get('Target'))
                result[x.get('Id')]=digest(parts[name])
        return result
    original_images=image_map(a,base);updated_images=image_map(b,word)
    byhash={v:k for k,v in original_images.items()}
    remapped=0
    for x in nb.iter():
        for attr,value in list(x.attrib.items()):
            if attr.startswith('{'+R+'}') and value in updated_images:
                assert updated_images[value] in byhash,('Word altered an image',value)
                x.set(attr,byhash[updated_images[value]]);remapped+=1
    styles=E.fromstring(base['word/styles.xml']);known={x.get(q('styleId')) for x in styles}
    used={x.get(q('val')) for x in new.findall('.//w:pStyle',NS)+new.findall('.//w:rStyle',NS)}
    assert used<=known,('Unknown style IDs after Word update',used-known)
    base['word/document.xml']=E.tostring(new,encoding='UTF-8',xml_declaration=True,standalone=True)
    core=E.fromstring(base['docProps/core.xml']);dc='{http://purl.org/dc/elements/1.1/}'
    for name,value in [('title','心电智能分析中的节律融合与自主决策研究——基于强化学习与大语言模型的科研Agent'),('subject','V7综合科研论文；V6课程论文模板')]:
        x=core.find(dc+name)
        if x is None:x=E.SubElement(core,dc+name)
        x.text=value
    base['docProps/core.xml']=E.tostring(core,encoding='UTF-8',xml_declaration=True,standalone=True)
    temp=DOC.with_suffix('.fields.tmp')
    with ZipFile(temp,'w') as z:
        for item in infos:z.writestr(item,base[item.filename])
    temp.replace(DOC)
    with ZipFile(ROOT/'paper/final/ECG_AI_课程论文_完整研究版V6.docx') as ref,ZipFile(DOC) as out:
        changes=[n for n in ref.namelist() if ref.read(n)!=out.read(n)]
        assert ref.read('word/styles.xml')==out.read('word/styles.xml')
        assert all(ref.read(n)==out.read(n) for n in ref.namelist() if n.startswith(('word/media/','word/footer')))
    report={'styles_identical_to_v6':True,'original_media_and_footers_preserved':True,'section_geometry_and_references_preserved':True,'word_field_cache_source':str(updated),'image_references_remapped':remapped,'changed_original_parts':changes,'final_docx_sha256':digest(DOC.read_bytes())}
    (V/'FIELD_REFRESH.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('updated',type=Path);args=p.parse_args();main(args.updated)
