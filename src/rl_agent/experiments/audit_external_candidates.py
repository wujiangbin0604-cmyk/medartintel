"""Verify official candidate headers/annotations without downloading unused signals."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import httpx
import wfdb
from ..common import ROOT,ARTIFACTS,write,read,sha256
from src.labels import AAMI_MAP


def candidate(name):
    base=f'https://physionet-open.s3.amazonaws.com/{name}/1.0.0/';folder=ROOT/'data/external/candidate_audit'/name;folder.mkdir(parents=True,exist_ok=True)
    with httpx.Client(follow_redirects=True,timeout=60.) as client:
        for filename in ('RECORDS','SHA256SUMS.txt','LICENSE.txt'):
            response=client.get(base+filename)
            if response.status_code==200:(folder/filename).write_bytes(response.content)
        records=(folder/'RECORDS').read_text().split();checksums={}
        for line in (folder/'SHA256SUMS.txt').read_text().splitlines():
            digest,path=line.split(maxsplit=1);checksums[path.strip().lstrip('*')]=digest
        def one(filename):
            path=folder/filename
            if path.exists() and sha256(path)==checksums[filename]:return True
            if filename not in checksums:return False
            response=client.get(base+filename);response.raise_for_status();path.write_bytes(response.content)
            if sha256(path)!=checksums[filename]:raise ValueError('Candidate official checksum mismatch')
            return True
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(one,[r+'.'+ext for r in records for ext in ('hea','atr')]))
    rows=[];total=Counter()
    for rid in records:
        header=wfdb.rdheader(str(folder/rid));path=folder/f'{rid}.atr';counts=Counter()
        if path.exists():
            ann=wfdb.rdann(str(folder/rid),'atr');counts=Counter(AAMI_MAP.get(s,'Other') for s in ann.symbol);total.update(counts)
        rows.append({'record':rid,'fs':header.fs,'leads':header.sig_name,'units':header.units,'samples':header.sig_len,
            'annotation_available':path.exists(),'class_counts':dict(counts),'header_sha256':sha256(folder/f'{rid}.hea'),
            'annotation_sha256':sha256(path) if path.exists() else None,'comments':header.comments})
    result={'status':'Completed','dataset':name,'source':f'https://physionet.org/content/{name}/1.0.0/',
        'license':'Open Data Commons Attribution License v1.0','records':rows,'record_count':len(rows),'annotation_class_counts':dict(total),
        'patient_identity':'No cross-record patient mapping has been confirmed in this audit; record IDs are not asserted to be distinct patients.',
        'compatibility':'Resampling, lead selection, past-only RR and expert-centered windows are technically feasible; actual candidate patient isolation and F support must be separately established before a study.',
        'scope':'Official checksum-verified headers and annotations only; no candidate signals or model experiments. INCART is the selected external study.'}
    write(ARTIFACTS/'external_transfer/candidate_audit'/f'{name}.json',result);return result


def main():
    rows=[candidate(name) for name in ('svdb','ltdb')]
    raw=ROOT/'data/external/incartdb';units=[]
    for rid in read(raw/'download_manifest.json')['records']:
        header=wfdb.rdheader(str(raw/rid));channel=header.sig_name.index('II')
        assert header.fs==257 and header.units[channel]=='mV'
        units.append({'record':rid,'lead':'II','fs':header.fs,'physical_unit':header.units[channel],'adc_gain':header.adc_gain[channel]})
    write(ARTIFACTS/'external_transfer/candidate_audit/incart_unit_audit.json',{'status':'Completed','records':units,'scope':'WFDB physical-value convention and header gains; units mV for all selected leads'})
    write(ARTIFACTS/'external_transfer/candidate_audit/summary.json',{'status':'Completed','candidates':[{'dataset':r['dataset'],'records':r['record_count'],'class_counts':r['annotation_class_counts']} for r in rows],
        'selected':'INCART; explicit32 Holter source IDs and verified NSVF support'})


if __name__=='__main__':main()
