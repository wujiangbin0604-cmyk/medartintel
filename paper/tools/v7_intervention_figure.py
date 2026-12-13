"""Replot one-fold interventions with matched random-direction controls."""
from pathlib import Path
import json,hashlib
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[2]
SOURCE=Path('D:/MedArtIntel_V7/results/rl_agent/intervention_v2/nsvf/fold0/summary.json')
OUT=ROOT/'paper/v7/figures/intervention'
def main():
    OUT.mkdir(exist_ok=True)
    raw=pd.DataFrame(json.loads(SOURCE.read_text(encoding='utf-8'))['rows'])
    raw=raw[(raw.protocol=='nsvf')&(raw.fold==0)]
    selected=raw[((raw['mode'].isin(['projection','equal_norm_projection']))&(raw.dose==0))|((raw['mode'].isin(['activation','random_activation']))&(raw.dose==1))].copy()
    assert len(selected)==60
    fields=['protocol','fold','seed','policy','mode','dose','random_control','reward_delta','action_change_rate_common_states','evaluated_patients','evaluated_beats']
    selected[fields].to_csv(OUT/'intervention_nsvf_fold0.csv',index=False,encoding='utf-8-sig')
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':16,'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False})
    seeds=[42,123,2026,3407,9527]
    fig,axes=plt.subplots(1,2,figsize=(11.8,5.7),sharey=True)
    for ax,mode,control,title in zip(axes,['projection','activation'],['equal_norm_projection','random_activation'],['Remove concept component','Add concept direction (dose +1)']):
        for i,seed in enumerate(seeds):
            concept=selected[(selected.seed==seed)&(selected['mode']==mode)]
            random=selected[(selected.seed==seed)&(selected['mode']==control)].reward_delta
            assert len(concept)==1 and len(random)==5
            mean=random.mean()
            ax.errorbar(i+.10,mean,yerr=[[mean-random.min()],[random.max()-mean]],fmt='o',capsize=5,color='#b57735',label='Random: mean and range' if i==0 else None)
            ax.plot(i-.10,float(concept.reward_delta.iloc[0]),'s',color='#326780',markersize=8,label='Concept direction' if i==0 else None)
        ax.axhline(0,color='#888',linestyle='--',linewidth=1)
        ax.set_xticks(range(5),[str(s) for s in seeds]);ax.set_xlabel('Policy seed');ax.set_title(title,fontsize=17)
        ax.grid(axis='y',alpha=.2)
    axes[0].set_ylabel('Mean reward change from unmodified policy')
    handles,labels=axes[0].get_legend_handles_labels();fig.legend(handles,labels,loc='upper center',bbox_to_anchor=(.5,.97),ncol=2,fontsize=15,frameon=False)
    fig.suptitle('NSVF: intervention specificity, outer fold 0',fontsize=19,y=1.04)
    fig.text(.5,.015,'5 policy seeds share 7 held-out patients; 5 random directions per seed. Ranges are not confidence intervals.',ha='center',fontsize=13)
    fig.tight_layout(rect=(0,.07,1,.87))
    for suffix in ['png','svg']:fig.savefig(OUT/f'intervention_nsvf_fold0.{suffix}',dpi=300,bbox_inches='tight')
    plt.close(fig)
    h=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    catalog=[{'name':'intervention_nsvf_fold0','kind':'data','title':'NSVF outer-fold-0 concept interventions with random controls','png':'intervention_nsvf_fold0.png','svg':'intervention_nsvf_fold0.svg','csv':'intervention_nsvf_fold0.csv','csv_sha256':h(OUT/'intervention_nsvf_fold0.csv'),'source_files':{str(SOURCE):h(SOURCE)},'filter':'protocol=nsvf, fold=0; projection/equal_norm_projection dose=0; activation/random_activation dose=+1','aggregation':'Each concept point is one policy seed; random controls are within-seed arithmetic mean and min/max over five directions. No patient CI or significance claim.','rows':60,'patients':int(selected.evaluated_patients.iloc[0]),'caption':'NSVF、outer fold0；5个策略种子共享同一7名留出患者。概念方向分别与等范数投影随机方向、同剂量随机激活对照；随机点为每种子5方向均值，线段为范围而非置信区间。'}]
    assert catalog[0]['patients']==7
    (OUT/'catalog.json').write_text(json.dumps(catalog,ensure_ascii=False,indent=2),encoding='utf-8')
    print('Intervention: 60 frozen rows, 5 seeds, 7 held-out patients.')
if __name__=='__main__':main()
