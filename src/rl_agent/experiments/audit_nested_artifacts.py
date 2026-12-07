"""All-fold live/cache equivalence and exact V2 class flow, beyond smoke tests."""
import numpy as np
import pandas as pd
import torch
from ..common import ROOT,ARTIFACTS,read,write
from ..data.evidence_cache import EvidenceCache
from ..data.nested_tools import NestedTools
from research_extensions.rhythm_fusion.src.data import load


def main():
    torch.set_num_threads(2);raw=load();lookup={str(v):i for i,v in enumerate(raw['sample_id'])};flows=[];checks=[]
    for protocol in ('nsv','nsvf'):
        split=read(ARTIFACTS/'patient_splits'/f'{protocol}_nested_v2.json')
        for fold in range(5):
            root=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}';source=EvidenceCache.load(root/'cache');parts=source.manifest['protocol']['partitions']
            lineage=read(root/'cache/lineage.json')
            for item in lineage:
                fit=set(item['fit_patients']);predict=set(item['prediction_patients']);outer=set(parts['outer_evaluation'])
                assert not fit&predict and not fit&outer
                if item['role']=='policy_train_oof':assert not fit&(set(parts['policy_validation'])|set(parts['calibration']))
                bundle=f"inner{item['inner_fold']}" if item['role']=='policy_train_oof' else 'final';tools=NestedTools(root,bundle)
                ids=np.flatnonzero(np.isin(source.groups,list(predict)))
                maximum=0.;count=0
                for k in range(len(source.manifest['classes'])):
                    candidates=ids[source.arrays['label'][ids]==k]
                    if not len(candidates):continue
                    i=int(candidates[0]);j=lookup[str(source.ids[i])]
                    for action in (0,1,2,3,4,5,6):
                        live=tools.execute(raw['waveform'][j],raw['rhythm_features'][j],raw['rhythm_valid_mask'][j],action)
                        cached=source.execute(i,action);assert np.array_equal(np.isfinite(live),np.isfinite(cached))
                        delta=float(np.nanmax(np.abs(live-cached)));assert delta<=2e-4,(protocol,fold,bundle,k,action,delta)
                        maximum=max(maximum,delta);count+=1
                checks.append({'protocol':protocol,'fold':fold,'bundle':bundle,'comparisons':count,'max_absolute_error':maximum,'fit_prediction_patient_overlap':0})
            for k,c in enumerate('NSVF'):
                row={'protocol':protocol,'outer_fold':fold,'Class':c,'Development Count':int(np.sum(raw['label']==k)),
                    'Evidence Cache Count':int(np.sum(source.arrays['label']==k)),
                    'Legal OOF Prediction Count':int(np.sum((source.arrays['label']==k)&np.isin(source.groups,parts['policy_train']))),
                    'Excluded By Task Label Space':int(np.sum(raw['label']==k)) if k>=len(source.manifest['classes']) else 0}
                for key,patients in parts.items():row[key+' Count']=int(np.sum((source.arrays['label']==k)&np.isin(source.groups,patients)))
                assert row['Legal OOF Prediction Count']==row['policy_train Count']
                flows.append(row)
    folder=ARTIFACTS/'data_audit';pd.DataFrame(flows).to_csv(folder/'class_flow_v2.csv',index=False)
    write(folder/'all_nested_cache_verification.json',{'status':'Completed','checks':checks,'model_bundles':len(checks),
        'comparisons':sum(r['comparisons'] for r in checks),'max_absolute_error':max(r['max_absolute_error'] for r in checks),
        'scope':'all ten caches and forty actual model bundles; class-conditioned real tool outputs; patient isolation and OOF-role class accounting'})
    print('Verified',len(checks),'bundles; maximum probability/feature error',max(r['max_absolute_error'] for r in checks))


if __name__=='__main__':main()
