"""Patient-level paired inference, separated seed/fold variability and Holm correction."""
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon,rankdata
from ..common import ARTIFACTS,read,write


def paired_stats(a,b,seed=42):
    d=np.asarray(a)-np.asarray(b);rng=np.random.default_rng(seed)
    bootstrap=np.mean(rng.choice(d,(5000,len(d)),replace=True),axis=1)
    nonzero=d[d!=0]
    if len(nonzero):
        result=wilcoxon(d,zero_method='wilcox',alternative='two-sided')
        ranks=rankdata(np.abs(nonzero));effect=float(np.sum(np.sign(nonzero)*ranks)/ranks.sum())
        p=float(result.pvalue)
    else:p,effect=1.,0.
    return {'patients':len(d),'mean_difference':float(d.mean()),'ci95':np.quantile(bootstrap,[.025,.975]).tolist(),
            'wilcoxon_p':p,'paired_rank_biserial':effect}


def holm(pvalues):
    order=np.argsort(pvalues);adjusted=np.zeros(len(pvalues));previous=0.
    for rank,index in enumerate(order):
        previous=max(previous,min(1.,pvalues[index]*(len(pvalues)-rank)));adjusted[index]=previous
    return adjusted.tolist()


def main():
    records=[];patient_rows=[]
    for path in ARTIFACTS.glob('nested_v2/*/fold*/evaluation/*/metrics.json'):
        d=read(path)
        if d.get('status')!='Completed':continue
        records.append({k:v for k,v in d.items() if not isinstance(v,(dict,list))})
        for group,m in d['native']['patients'].items():
            patient_rows.append({'protocol':d['protocol'],'method':d['method'],'outer_fold':d['outer_fold'],'seed':d['seed'],'patient':group,
                                 **{k:v for k,v in m.items() if not isinstance(v,(dict,list))}})
    if not records:return
    folder=ARTIFACTS/'formal_summary';folder.mkdir(exist_ok=True)
    table=pd.DataFrame(records);patients=pd.DataFrame(patient_rows)
    table.to_csv(folder/'method_outer_seed.csv',index=False);patients.to_csv(folder/'patient_results.csv',index=False)
    comparisons=[]
    for protocol in sorted(patients.protocol.unique()):
        subset=patients[patients.protocol==protocol]
        average=subset.groupby(['method','patient']).average_reward.mean().unstack('method')
        if 'B04_Fusion' not in average:continue
        for method in average.columns:
            references=['B04_Fusion']
            if method.startswith('M_'):references+=['B03_CNN','B08_Rule','B09_Greedy','B10_Supervised']
            for reference in references:
                if reference not in average or method==reference:continue
                valid=average[[method,reference]].dropna()
                if len(valid)>0:
                    comparisons.append({'protocol':protocol,'method':method,'reference':reference,
                        'estimand':'equal-patient task utility, seeds averaged within patient; patient CI excludes seed uncertainty',**paired_stats(valid[method],valid[reference])})
    if comparisons:
        corrected=holm([r['wilcoxon_p'] for r in comparisons])
        for row,value in zip(comparisons,corrected):row['holm_adjusted_p']=value
    write(folder/'patient_statistics.json',{'status':'Completed','comparisons':comparisons,'family':'all prespecified protocol/method comparisons: all vs B04, RL additionally vs CNN, rule, greedy and supervised; joint Holm correction'})
    variability={}
    for (protocol,method),group in table.groupby(['protocol','method']):
        seed_means=group.groupby('seed').mean_reward.mean();fold_means=group.groupby('outer_fold').mean_reward.mean()
        variability[f'{protocol}/{method}']={'seed_sd':float(seed_means.std(ddof=0)),'outer_fold_sd':float(fold_means.std(ddof=0)),
                                           'completed_runs':len(group),'outer_folds':int(group.outer_fold.nunique())}
    write(folder/'variability.json',variability)


if __name__=='__main__':main()
