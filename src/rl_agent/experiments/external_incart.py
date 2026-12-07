"""Official INCART acquisition and patient-linked, resampled ECG beat adaptation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import re
import numpy as np
import httpx
import wfdb
from scipy.signal import resample_poly
from ..common import ROOT,ARTIFACTS,read,write,sha256
from src.labels import AAMI_MAP
from src.preprocessing.filters import FilterConfig,filter_continuous
from research_extensions.rhythm_fusion.src.data import event_positions,rhythm_at

BASE='https://physionet-open.s3.amazonaws.com/incartdb/1.0.0/'
RAW=ROOT/'data/external/incartdb'


def download():
    RAW.mkdir(parents=True,exist_ok=True)
    with httpx.Client(follow_redirects=True,timeout=60.) as client:
        for name in ('RECORDS','SHA256SUMS.txt','files-patients-diagnoses.txt','record-descriptions.txt','LICENSE.txt'):
            response=client.get(BASE+name)
            if response.status_code==200:(RAW/name).write_bytes(response.content)
        checksum={}
        for line in (RAW/'SHA256SUMS.txt').read_text().splitlines():
            digest,name=line.split(maxsplit=1);checksum[name.strip().lstrip('*')]=digest
        records=(RAW/'RECORDS').read_text().split()
        files=[f'{rid}.{ext}' for rid in records for ext in ('hea','atr','dat')]
        def one(name):
            path=RAW/name
            if path.is_file() and sha256(path)==checksum[name]:return
            response=client.get(BASE+name);response.raise_for_status()
            tmp=path.with_suffix(path.suffix+'.part');tmp.write_bytes(response.content)
            if sha256(tmp)!=checksum[name]:raise ValueError('External source checksum mismatch '+name)
            tmp.replace(path)
        with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(one,files))
    write(RAW/'download_manifest.json',{'status':'Completed','records':records,'source':'https://physionet.org/content/incartdb/1.0.0/',
          'mirror':BASE,'license':'Open Data Commons Attribution License v1.0','hashes':{name:checksum[name] for name in files}})
    print('INCART downloaded and SHA256 verified',len(records),flush=True)


def build():
    manifest=read(RAW/'download_manifest.json');output=ROOT/'data/external/incart_processed'
    output.mkdir(parents=True,exist_ok=True)
    if (output/'development.npz').exists():return
    waves=[];labels=[];groups=[];ids=[];records=[];samples=[];rrs=[];masks=[];audit=[]
    for rid in manifest['records']:
        header=wfdb.rdheader(str(RAW/rid));patients=[re.search(r'patient\s+(\d+)',c,re.I) for c in header.comments]
        patients=[m.group(1) for m in patients if m]
        if len(set(patients))!=1:raise ValueError('Missing/ambiguous INCART patient number')
        group='incart_patient_'+patients[0]
        channel=next(i for i,name in enumerate(header.sig_name) if name.upper()=='II')
        if header.units[channel]!='mV':raise ValueError(f'INCART lead II must be mV, got {header.units[channel]} in {rid}')
        record=wfdb.rdrecord(str(RAW/rid),channels=[channel])
        if record.fs!=257 or record.units[0]!='mV':raise ValueError(f'Unexpected INCART lead II metadata in {rid}: fs={record.fs}, units={record.units}')
        signal=resample_poly(record.p_signal[:,0],360,257).astype(np.float64)
        filtered,safe=filter_continuous(signal,360.,FilterConfig())
        ann=wfdb.rdann(str(RAW/rid),'atr');positions=np.rint(ann.sample*360/257).astype(np.int64)
        beats=event_positions(positions,ann.symbol)
        counts=np.zeros(5,dtype=int);included=np.zeros(4,dtype=int)
        for j,(sample,symbol) in enumerate(zip(positions,ann.symbol)):
            label=AAMI_MAP.get(symbol)
            if label is not None and label in 'NSVFQ':counts['NSVFQ'.index(label)]+=1
            if label not in ('N','S','V','F'):continue
            start,stop=sample-108,sample+145
            if start<0 or stop>len(signal) or not np.all(safe[start:stop]):continue
            wave=filtered[start:stop]
            if not np.isfinite(wave).all() or np.ptp(wave)<1e-8:continue
            features,mask,_=rhythm_at(beats,int(sample),360.)
            waves.append(wave[None].astype(np.float32));labels.append('NSVF'.index(label));groups.append(group)
            ids.append(f'incart:{rid}:{j}');records.append(rid);samples.append(sample);rrs.append(features);masks.append(mask)
            included['NSVF'.index(label)]+=1
        audit.append({'record_id':rid,'patient_group':group,'source_fs':257,'target_fs':360,'lead':'II','raw_counts':counts.tolist(),'included_counts':included.tolist()})
        print('INCART processed',rid,group,int(included.sum()),flush=True)
    np.savez_compressed(output/'development.npz',waveform=np.stack(waves),label=np.array(labels,np.int64),subject_group=np.array(groups),
       sample_id=np.array(ids),record_id=np.array(records),annotation_sample=np.array(samples),rhythm_features=np.stack(rrs),rhythm_valid_mask=np.stack(masks))
    patients=sorted(set(groups));order=np.random.default_rng(20261207).permutation(patients).tolist()
    parts={'base_adaptation':order[:10],'policy_adaptation':order[10:18],'calibration':order[18:22],'outer_evaluation':order[22:]}
    supports={k:np.bincount(np.array(labels)[np.isin(groups,v)],minlength=4).tolist() for k,v in parts.items()}
    write(output/'manifest.json',{'status':'Completed','records':audit,'samples':len(labels),'patients':len(patients),'partitions':parts,
       'class_support':supports,'sha256':sha256(output/'development.npz'),'source_manifest_sha256':sha256(RAW/'download_manifest.json'),
       'parameters':{'resample':'polyphase 360/257','filter':'0.5-40Hz Butterworth SOS filtfilt','window':[-108,144],'units':'mV','lead':'II'},
       'limitations':['INCART annotations mark QRS centers and can be misaligned; no manual relocation.','Patient ID identifies original Holter recording, shared across all extracted records.','External evaluation classes depend on actual support; no invented F performance.']})
    print('INCART complete',len(labels),'beats',len(patients),'patients',supports,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--stage',choices=['download','build','all'],default='all');a=p.parse_args()
    if a.stage in ('download','all'):download()
    if a.stage in ('build','all'):build()
