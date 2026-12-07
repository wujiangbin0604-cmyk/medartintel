"""Count-only target-domain partition and fixed label/interaction budgets."""
from collections import defaultdict
import numpy as np
from ..common import ROOT,ARTIFACTS,read,write
from .split_v2 import digest


def build():
    path=ARTIFACTS/'patient_splits/incart_transfer_v2.json'
    if path.exists():return read(path)
    source=read(ROOT/'data/external/incart_processed/manifest.json');counts=defaultdict(lambda:np.zeros(4,dtype=int))
    for row in source['records']:counts[row['patient_group']]+=row['included_counts']
    test=source['partitions']['outer_evaluation'];pool=sorted(set(counts)-set(test));rng=np.random.default_rng(20261207)
    # Preserve the initial untouched outer patients; rebalance development roles by counts only.
    for attempt in range(100000):
        order=rng.permutation(pool).tolist()
        parts={'base_adaptation':order[:8],'policy_train':order[8:14],'policy_validation':order[14:18],'calibration':order[18:22],
            'outer_evaluation':test}
        supports={key:np.sum([counts[g] for g in groups],axis=0).tolist() for key,groups in parts.items()}
        if all(min(supports[key])>=2 for key in parts):break
    else:raise RuntimeError('No feasible target patient class coverage')
    result={'version':'incart-patient-transfer-v2','seed':20261207,'source_sha256':source['sha256'],
        'partitions':parts,'supports':supports,'attempt':attempt,'label_budgets_per_class':[10,50,200],
        'interaction_budgets':[2000,10000,25000],'seed_policy':42,'source_fold':0,'source_algorithm':'dqn',
        'groups':{'T01':['frozen','frozen'],'T02':['adapted','frozen'],'T03':['frozen','finetuned'],
                  'T04':['adapted','finetuned'],'T05':['scratch','scratch']},
        'selection':'fixed count-only development role partition; original external outer patients unchanged; no model results consulted',
        'neural_adaptation':'CNN and Fusion initialize source weights; fit a new scaler on target base-adaptation labels only; 12 epochs',
        'classical_adaptation':'LR and RF refit on the same target labels for T02/T04 and T05; no warm-start claim',
        'frozen_calibration':'T01/T03 preserve source scaler and source temperatures',
        'adapted_calibration':'T02/T04/T05 use independent target calibration patients only',
        'budget_scope':'per-class caps; report actual rare-class labels and actual unique adaptation patients; training and evaluation natural patients remain disjoint'}
    result['split_sha256']=digest(result);write(path,result)
    return result


if __name__=='__main__':print(build())
