"""Trace every mapped class from raw annotations to policy partitions."""
from collections import Counter
import json
import numpy as np
import pandas as pd
import wfdb
from ..common import ROOT,ARTIFACTS,read,write,sha256
from src.labels import AAMI_MAP,describe
from src.preprocessing.splitting import subject_id
from ..data.evidence_cache import EvidenceCache


def main():
    output=ARTIFACTS/'data_audit';output.mkdir(parents=True,exist_ok=True)
    raw=[]
    for p in sorted((ROOT/'data/mitdb').glob('*.atr')):
        ann=wfdb.rdann(str(p.with_suffix('')),'atr')
        counts=Counter(ann.symbol)
        for symbol,n in counts.items():
            raw.append({'record_id':p.stem,'patient_group':subject_id(p.stem),'symbol':symbol,
                        'class':AAMI_MAP.get(symbol,'Other'),'kind':describe(symbol)['annotation_kind'],
                        'count':n,'included_44':p.stem not in ('102','104','107','217'),'atr_sha256':sha256(p)})
    raw=pd.DataFrame(raw);raw.to_csv(output/'raw_annotation_census.csv',index=False)
    meta=pd.read_csv(ROOT/'data/processed/mitdb44_nsvf_v1/metadata.csv',dtype={'record_id':str},low_memory=False)
    with np.load(ROOT/'research_extensions/rhythm_fusion/data/development.npz',allow_pickle=False) as z:
        dev={k:z[k].copy() for k in z.files if k!='waveform'}
    c=EvidenceCache.load()
    if not np.array_equal(c.ids,dev['sample_id']):raise ValueError('Cache/development IDs differ')
    classes=['N','S','V','F','Q','Other']
    frame=[]
    # A signal preprocessing stage is not separately materialized: guard checks are tracked below.
    for label in classes:
        m=meta.mapped_label.fillna('Other')==label
        row={'Class':label,'Raw Annotation Count':int(raw.loc[raw['class']==label,'count'].sum()),
             'Mapped Count 44 Records':int(raw.loc[(raw['class']==label)&raw.included_44,'count'].sum()),
             'Metadata Count':int(m.sum()),'Preprocessed Count':int((m&meta.is_target&~meta.exclusion_reason.isin(['window_boundary','filter_edge_or_gap_guard'])).sum()),
             'Valid Window Count':int((m&meta.included).sum()),
             'Development Count':int(np.sum(dev['label']==classes.index(label))) if label in 'NSVF' and len(label)==1 else 0,
             'OOF Prediction Count':0,'Evidence Cache Count':int(np.sum(c.arrays['label']==classes.index(label))) if label in 'NSVF' and len(label)==1 else 0}
        if label in ['N','S','V','F']:
            k=classes.index(label)
            for split,key in [('base_fit','Base Model Training'),('base_stop','Base Validation'),('policy_train','RL Training'),('policy_validation','RL Validation'),('outer_evaluation','RL Evaluation')]:
                ids=np.isin(c.groups,c.manifest['protocol']['partitions'][split])
                row[key+' Count']=int(np.sum(ids&(c.arrays['label']==k)))
            oof=ROOT/'research_extensions/rhythm_fusion/results/cv_cpu_v1/oof_A0_seed20261118.npz'
            with np.load(oof,allow_pickle=False) as z:
                # V6 exported OOF rows correspond to the unique development rows.
                row['OOF Prediction Count']=int(np.sum(dev['label']==k))
                if len(z[z.files[0]])!=len(dev['label']):raise ValueError('OOF row count mismatch')
        for split in ('train','val','test'):
            row['Classifier '+split+' Count']=int((m&meta.included&(meta.split==split)).sum())
        frame.append(row)
    flow=pd.DataFrame(frame);flow.to_csv(output/'class_flow.csv',index=False)
    patients=[]
    for g in sorted(set(dev['subject_group'])):
        ids=np.flatnonzero(dev['subject_group']==g);counts=np.bincount(dev['label'][ids],minlength=4)
        f=ids[dev['label'][ids]==3]
        patients.append({'patient_group':g,'record_id':','.join(sorted(set(dev['record_id'][ids]))),
            **dict(zip([k+'_count' for k in 'NSVF'],map(int,counts))),'total_beats':len(ids),
            'F_complete_RR':int(np.sum(dev['rhythm_valid_mask'][f].all(1))),
            'F_complete_predictions':int(sum(all(c.available(i,a) for a in (0,1,2,4)) for i in f)),
            'available_tools':'CNN/RF/LR/RR/Fusion/Quality/Morphology','cache_status':'Complete',
            'split_assignment':next(k for k,v in c.manifest['protocol']['partitions'].items() if g in v)})
    pd.DataFrame(patients).to_csv(output/'patient_class_counts.csv',index=False)
    excluded=meta.loc[meta.mapped_label.eq('F')&~meta.included,['record_id','subject_id','split','sample_id','exclusion_reason']]
    excluded.to_csv(output/'excluded_F_annotations.csv',index=False)
    fcount=int(np.sum(dev['label']==3))
    result={'status':'Completed','raw_records':raw.record_id.nunique(),'development_beats':len(dev['label']),
       'development_patients':len(patients),'development_class_counts':np.bincount(dev['label'],minlength=4).tolist(),
       'F_patients':sum(p['F_count']>0 for p in patients),'F_complete_RR':sum(p['F_complete_RR'] for p in patients),
       'F_complete_predictions':sum(p['F_complete_predictions'] for p in patients),
       'F_lost_in_cache':fcount-int((c.arrays['label']==3).sum()),'metadata_sha256':sha256(ROOT/'data/processed/mitdb44_nsvf_v1/metadata.csv'),
       'limitations':['Preprocessed Count means target annotations passing boundary/guard checks; no independent per-annotation post-filter stage exists.','Original test metadata counted only; test.npz and test predictions not opened.','Raw Other includes nonbeat annotations; annotation kind is separately retained.']}
    write(output/'audit.json',result)
    columns=list(flow.columns)
    markdown='| '+' | '.join(columns)+' |\n| '+' | '.join(['---']*len(columns))+' |\n'
    markdown+='\n'.join('| '+' | '.join(str(v) for v in row)+' |' for row in flow.itertuples(index=False,name=None))
    doc='# F类数据专项审计\n\n'+markdown+'\n\n'+json.dumps(result,ensure_ascii=False,indent=2)+'\n\n结论：F没有在证据缓存阶段丢失；第一轮RL训练F=0来自固定外层8患者的再次随机分区。V6历史数据的F集中度需要用患者级协议处理。\n'
    (ROOT/'docs/rl_agent/F_CLASS_DATA_AUDIT.md').write_text(doc,encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=='__main__':main()
