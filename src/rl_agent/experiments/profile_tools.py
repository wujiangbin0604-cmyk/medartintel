"""Single-beat warm inference timings, including on-demand causal RR extraction."""
import argparse
import time
import numpy as np
import torch
import wfdb
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..data.nested_tools import NestedTools
from ..data.patient_split import indices_for
from research_extensions.rhythm_fusion.src.data import load,event_positions,rhythm_at
from .run_nested_cv import source_for,task


def profile(protocol,fold,n=50):
    def work():
        torch.set_num_threads(2)
        source=source_for(protocol,fold);raw=load();lookup={str(v):i for i,v in enumerate(raw['sample_id'])}
        ids=indices_for(source,'calibration');ids=ids[np.linspace(0,len(ids)-1,min(n,len(ids)),dtype=int)]
        root=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}';tools=NestedTools(root);annotations={};times={str(a):[] for a in range(7)}
        for j,index in enumerate(ids):
            row=lookup[str(source.ids[index])];wave=raw['waveform'][row];rr=raw['rhythm_features'][row];mask=raw['rhythm_valid_mask'][row]
            rid=str(raw['record_id'][row]);sample=int(raw['annotation_sample'][row])
            if rid not in annotations:
                ann=wfdb.rdann(str(ROOT/'data/mitdb'/rid),'atr')
                annotations[rid]=event_positions(ann.sample,ann.symbol)
            for action in range(7):
                # First complete sample warms kernels; subsequent samples are measured.
                extra=0.
                if action==3:
                    start=time.perf_counter();rr,mask,_=rhythm_at(annotations[rid],sample,360.);extra=1000*(time.perf_counter()-start)
                tools.execute(wave,rr,mask,action)
                if j:times[str(action)].append({**tools.last_timing,'rr_feature_ms':extra,
                    'total_ms':tools.last_timing['total_ms']+extra})
        measured={a:{'n':len(v),'p50_ms':float(np.median([t['total_ms'] for t in v])),
            'p95_ms':float(np.quantile([t['total_ms'] for t in v],.95)),
            'preprocessing_p50_ms':float(np.median([t['preprocessing_ms'] for t in v])),
            'forward_or_feature_p50_ms':float(np.median([t['forward_or_feature_ms'] for t in v])),
            'rr_feature_p50_ms':float(np.median([t['rr_feature_ms'] for t in v]))} for a,v in times.items()}
        result={'status':'Completed','protocol':protocol,'fold':fold,'n':len(ids)-1,'tool_latency':measured,
            'model_load_ms_once':tools.load_ms,'torch_threads':2,'scope':'warm single-beat final-bundle inference; prefiltered windows; RR extracted causally on demand; CPU under concurrent training load',
            'cache_sha256':source.manifest['cache_sha256'],'checkpoint_hashes':source.manifest['checkpoint_hashes'],'samples':times}
        write(root/'tool_timing.json',result)
        manifest=read(root/'cache/manifest.json');manifest['tool_latency']=measured
        manifest['tool_timing_sha256']=sha256(root/'tool_timing.json');write(root/'cache/manifest.json',manifest)
        return {'path':str(root/'tool_timing.json'),'n':len(ids)-1}
    return task(f'profile_{protocol}_fold{fold}',{'stage':'tool_timing','protocol':protocol,'outer_fold':fold},work)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--n',type=int,default=50);a=p.parse_args()
    for protocol in ('nsv','nsvf'):
        for fold in range(5):profile(protocol,fold,a.n)
