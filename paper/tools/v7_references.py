"""Retrieve primary bibliographic metadata; do not invent missing DOIs."""
from pathlib import Path
import urllib.request,urllib.parse,json,re,time,csv,html,concurrent.futures
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'paper/v7';OUT.mkdir(exist_ok=True)
TARGETS=[
('moody2001','10.1109/51.932724',''),('goldberger2000','10.1161/01.CIR.101.23.e215',''),
('dechazal2004','10.1109/TBME.2004.827359',''),('kiranyaz2016','10.1109/TBME.2015.2468589',''),
('acharya2017','10.1016/j.compbiomed.2017.08.022',''),('mondejar2019','10.1016/j.bspc.2018.08.007',''),
('chawla2002','10.1613/jair.953',''),('mnih2015','10.1038/nature14236',''),
('vanhasselt2016','10.1609/aaai.v30i1.10295',''),('dabney2018','10.1609/aaai.v32i1.11791',''),
('pan2010','10.1109/TKDE.2009.191',''),('hewitt2019','10.18653/v1/D19-1275',''),
('holm1979','','https://www.ime.usp.br/~abe/lista/pdf4R8xPVzCnX.pdf'),('vancalster2019','10.1186/s12916-019-1466-7',''),
('collins2024','10.1136/bmj-2023-078378',''),('schick2023','10.52202/075280-2997',''),
('guo2017','','https://proceedings.mlr.press/v70/guo17a.html'),
('sundararajan2017','','https://proceedings.mlr.press/v70/sundararajan17a.html'),
('elyaniv2010','','https://jmlr.org/papers/v11/el-yaniv10a.html'),
('geifman2017','','https://proceedings.neurips.cc/paper/2017/hash/4a8423d5e91fda00bb7e46540e2b0cf1-Abstract.html'),
('bellemare2017','','https://proceedings.mlr.press/v70/bellemare17a.html'),
('chow2015','','https://proceedings.neurips.cc/paper/2015/hash/64223ccf70bbb65a3a4aceac37e21016-Abstract.html'),
('shim2018','','https://proceedings.neurips.cc/paper/2018/hash/e5841df2166dd424a57127423d276bbe-Abstract.html'),
('kornblith2019','','https://proceedings.mlr.press/v97/kornblith19a.html'),
('yao2023','','https://arxiv.org/abs/2210.03629'),
('incart','','https://physionet.org/content/incartdb/1.0.0/'),
('sutton2018','','https://www.andrew.cmu.edu/course/10-703/textbook/BartoSutton.pdf'),
]
def retrieve(item):
    key,doi,url=item
    if doi:url='https://api.crossref.org/works/'+urllib.parse.quote(doi,safe='')
    path=OUT/'reference_metadata'/f'{key}.json';path.parent.mkdir(exist_ok=True)
    if path.exists():return json.loads(path.read_text(encoding='utf-8'))
    req=urllib.request.Request(url,headers={'User-Agent':'MedArtIntel-research-bibliography/1.0','Accept':'application/json' if doi else 'text/html'})
    op=urllib.request.build_opener(urllib.request.ProxyHandler({'http':'http://127.0.0.1:7897','https':'http://127.0.0.1:7897'}))
    row={'key':key,'doi':doi,'url':url,'checked':'2026-12-12'}
    try:
        with op.open(req,timeout=28) as response:data=response.read();row['http_status']=response.status
        if doi:
            x=json.loads(data)['message'];row.update(title=x.get('title',[''])[0],authors=[' '.join([a.get('given',''),a.get('family','')]).strip() for a in x.get('author',[])],
                year=x.get('published',x.get('issued',{})).get('date-parts',[[None]])[0][0],venue=x.get('container-title',[''])[0],volume=x.get('volume',''),issue=x.get('issue',''),pages=x.get('page',''),retrieved_metadata=x,status='metadata_verified')
        elif url.endswith('.pdf'):
            row.update(status='primary_pdf_retrieved',bytes=len(data));(path.with_suffix('.pdf')).write_bytes(data)
        else:
            source=data.decode('utf-8',errors='replace')
            meta={}
            for tag in re.findall(r'<meta\b[^>]+>',source,re.I):
                attrs=dict(re.findall(r'(\w+)=[\"\']([^\"\']*)[\"\']',tag))
                name=attrs.get('name',attrs.get('property',''));value=html.unescape(attrs.get('content',''))
                if name:meta.setdefault(name,[]).append(value)
            title=meta.get('citation_title',meta.get('DC.title',meta.get('og:title',[''])))[0]
            if not title:
                match=re.search(r'<title>(.*?)</title>',source,re.S|re.I);title=html.unescape(re.sub('<[^>]+>','',match[1])).strip() if match else ''
            row.update(status='primary_record_retrieved',title=title,authors=meta.get('citation_author',meta.get('DC.creator',[])),date=meta.get('citation_publication_date',meta.get('citation_date',[])),metadata=meta)
        path.write_text(json.dumps(row,ensure_ascii=False,indent=2),encoding='utf-8')
    except Exception as ex:row.update(status='retrieval_failed',error=str(ex))
    return row
if __name__=='__main__':
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:rows=list(pool.map(retrieve,TARGETS))
    (OUT/'REFERENCES_RAW.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps([{'key':r['key'],'status':r['status'],'title':r.get('title',''),'year':r.get('year')} for r in rows],ensure_ascii=False))
