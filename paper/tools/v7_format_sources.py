"""Read primary bibliographic records for the format-only revision."""
from pathlib import Path
import urllib.request, concurrent.futures, json, re
from pypdf import PdfReader
ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/'paper/v7_format_final';OUT.mkdir(exist_ok=True)
TMP=Path('D:/ECG-Experience-Runs/v7-format-20261213/sources');TMP.mkdir(parents=True,exist_ok=True)
URLS={
 'geifman2017':'https://proceedings.neurips.cc/paper_files/paper/2017/file/4a8423d5e91fda00bb7e46540e2b0cf1-Bibtex.bib',
 'chow2015':'https://proceedings.neurips.cc/paper_files/paper/2015/file/64223ccf70bbb65a3a4aceac37e21016-Bibtex.bib',
 'shim2018':'https://proceedings.neurips.cc/paper_files/paper/2018/file/e5841df2166dd424a57127423d276bbe-Bibtex.bib',
 'dabney2018':'https://cdn.aaai.org/ojs/11791/11791-13-15319-1-2-20201228.pdf',
 'vanhasselt2016':'https://cdn.aaai.org/ojs/10295/10295-13-13823-1-2-20201228.pdf',
 'holm1979':'https://www.ime.usp.br/~abe/lista/pdf4R8xPVzCnX.pdf',
 'schick2023':'https://proceedings.neurips.cc/paper_files/paper/2023/hash/d842425e4bf79ba039352da0f658a906-Abstract-Conference.html',
 'yao2023':'https://openreview.net/forum?id=WE_vluYUL-X',
}
def fetch(k,u):
 row={'key':k,'url':u,'accessed':'2026-12-13'}
 try:
  op=urllib.request.build_opener(urllib.request.ProxyHandler({'https':'http://127.0.0.1:7897'}))
  data=op.open(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=35).read()
  if u.endswith('.pdf'):
   p=TMP/(k+'.pdf');p.write_bytes(data);r=PdfReader(p)
   row.update(pages=len(r.pages),first_page_text=r.pages[0].extract_text(),last_page_text=r.pages[-1].extract_text())
  else:row['text']=data.decode('utf-8',errors='replace')
  row['status']='retrieved'
 except Exception as e:row.update(status='unavailable',error=str(e))
 return row
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:rows=list(ex.map(lambda x:fetch(*x),URLS.items()))
r=PdfReader(ROOT/'paper/v7/reference_metadata/sutton2018.pdf')
rows.append({'key':'sutton2018','url':'https://mitpress.mit.edu/9780262039246/reinforcement-learning/','accessed':'2026-12-13','status':'retrieved_preexisting_book_frontmatter','text':'\n'.join(p.extract_text() for p in r.pages[:7])})
(OUT/'PRIMARY_SOURCE_RECORDS.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
for x in rows:
 print(x['key'],x['status'])
 if 'text' in x:
  if x['key'] in ['geifman2017','chow2015','shim2018']:print(x['text'][:2400])
  elif x['key']=='sutton2018':print('\n'.join(l for l in x['text'].splitlines() if re.search('Cambridge|London|MIT Press|Massachusetts',l)))
 else:
  print(x.get('first_page_text','')[-160:]);print(x.get('last_page_text','')[-180:])
