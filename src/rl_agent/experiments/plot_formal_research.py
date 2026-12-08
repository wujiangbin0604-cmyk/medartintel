"""Artifact-only scientific figures; unavailable experiments stay Planned."""
import argparse
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import PathPatch,Rectangle
from matplotlib.path import Path
from matplotlib.colors import ListedColormap
from ..common import ROOT,ARTIFACTS,read,write,sha256

TITLES=['Class distribution','Patient class heatmap','F class sample flow','Outer patient partitions','Outer class support',
 'DQN seed reward','Double DQN seed reward','QR-DQN seed reward','Q loss','Exploration epsilon','Tool calls during training',
 'Coverage during training','Risk during training','Observed outer-policy action distribution','Macro-F1 comparison','Balanced accuracy',
 'Class recall','F recall','F coverage','Risk coverage','AURC','Performance cost Pareto','Patient performance','Tool frequency',
 'Ablation heatmap','Error penalty sensitivity','Abstention cost sensitivity','Tool cost sensitivity','Classification abstention tradeoff',
 'QR risk parameters','Tool transitions','Class conditioned transitions','Observed decision-path frequency','Seed action agreement','CKA similarity',
 'Hidden representation PCA','Linear probes','Concept intervention','Random direction controls','Intervention dose response',
 'External classification','Zero shot transfer','Few shot learning','Scratch reference','Noise robustness','Tool cost shift','Patient generalization']
COLORS=['#2563eb','#7c3aed','#0d9488','#d97706']
OUTPUT=ROOT/'figures/rl_agent/v2'


class Figures:
    def __init__(self):
        OUTPUT.mkdir(parents=True,exist_ok=True);self.records=[]
        plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,'axes.spines.right':False,
            'svg.fonttype':'none','savefig.dpi':300,'axes.prop_cycle':plt.cycler(color=COLORS)})

    def save(self,number,fig,data,sources,caption,config=None):
        name=f'V2_Fig{number:02d}';base=OUTPUT/name
        frame=pd.DataFrame(data);frame.to_csv(base.with_suffix('.csv'),index=False)
        metadata={'id':name,'title':TITLES[number-1],'caption':caption,'config':config or {},
            'sources':{str(p.relative_to(ROOT).as_posix()):sha256(p) for p in sources},
            'rows':frame.replace({np.nan:None}).to_dict('records'),'png_dpi':300}
        write(base.with_suffix('.json'),metadata)
        fig.savefig(base.with_suffix('.png'),dpi=300,bbox_inches='tight',facecolor='white')
        fig.savefig(base.with_suffix('.svg'),bbox_inches='tight',facecolor='white');plt.close(fig)
        self.records.append({'figure_id':name,'number':number,'title':TITLES[number-1],'status':'Completed','caption':caption,
            **{ext:str(base.with_suffix('.'+ext).relative_to(ROOT).as_posix()) for ext in ('png','svg','csv','json')}})

    def audit(self):
        path=ARTIFACTS/'data_audit/class_flow.csv';flow=pd.read_csv(path);frame=flow[flow.Class.isin(list('NSVF'))]
        stages=['Raw Annotation Count','Mapped Count 44 Records','Valid Window Count','Development Count']
        fig,ax=plt.subplots(figsize=(11,4.8));x=np.arange(4);data=[]
        for j,key in enumerate(stages):
            values=frame[key].to_numpy();bars=ax.bar(x+(j-1.5)*.2,values,.19,label=key,color=COLORS[j])
            for i,v in enumerate(values):data.append({'Class':frame.Class.iloc[i],'Stage':key,'Count':int(v)})
            ax.bar_label(bars,fontsize=7,rotation=90,padding=3)
        ax.set(xticks=x,xticklabels=frame.Class,yscale='log',ylabel='Beat count (log scale)',title='Raw, mapped, valid and development beats')
        ax.set_ylim(100,400000);ax.legend(loc='upper right',fontsize=8)
        self.save(1,fig,data,[path],'Raw includes all 48 records. Mapped and valid use the 44-record cohort. Development excludes untouched original holdout.')
        path=ARTIFACTS/'data_audit/patient_class_counts.csv';patients=pd.read_csv(path);values=patients[[f'{c}_count' for c in 'NSVF']].to_numpy()
        fig,ax=plt.subplots(figsize=(8,12));image=ax.imshow(np.log1p(values),aspect='auto',cmap='Blues')
        ax.set(xticks=range(4),xticklabels=list('NSVF'),yticks=range(len(patients)),yticklabels=patients.patient_group,title='Development class support by patient')
        for i in range(len(patients)):
            for j in range(4):ax.text(j,i,str(values[i,j]),ha='center',va='center',fontsize=7,color='white' if np.log1p(values[i,j])>6 else '#172033')
        fig.colorbar(image,ax=ax,label='log(1 + beat count)',shrink=.6)
        self.save(2,fig,patients.to_dict('records'),[path],'All 37 development patient groups. Numbers show actual beat counts; colors use log(1+count).')
        protocol_path=ARTIFACTS/'patient_splits/nsvf_nested_v2.json';protocol=read(protocol_path);support=protocol['folds'][0]['supports'];f=frame[frame.Class=='F'].iloc[0]
        nodes=[{'Raw F':int(f['Raw Annotation Count'])},{'Valid windows':int(f['Valid Window Count']),'Window excluded':3},
            {'Development':429,'Untouched holdout':371,'Excluded':3},
            {**{key:int(support[key][3]) for key in ('policy_train','policy_validation','calibration','outer_evaluation')},'Untouched':371,'Excluded':3}]
        links=[(0,'Raw F',1,'Valid windows',800),(0,'Raw F',1,'Window excluded',3),(1,'Valid windows',2,'Development',429),
            (1,'Valid windows',2,'Untouched holdout',371),(1,'Window excluded',2,'Excluded',3)]
        links += [(2,'Development',3,key,int(support[key][3])) for key in support if key in nodes[3]]
        links += [(2,'Untouched holdout',3,'Untouched',371),(2,'Excluded',3,'Excluded',3)]
        fig,ax=plt.subplots(figsize=(13,6));positions={};scale=.7/803
        for col,items in enumerate(nodes):
            heights=[max(.025,n*scale) for n in items.values()];top=(1+sum(heights)+.02*(len(heights)-1))/2
            for (label,n),h in zip(items.items(),heights):
                bottom=top-h;positions[(col,label)]=(col,bottom+(h-n*scale)/2,n*scale);top=bottom-.02
                ax.add_patch(Rectangle((col-.025,bottom),.05,h,color=COLORS[col],alpha=.85))
                readable={'policy_train':'RL training','policy_validation':'RL validation','calibration':'Calibration','outer_evaluation':'Outer evaluation'}.get(label,label)
                text=f'{readable}: {n}' if n<50 else f'{readable}\n{n}'
                ax.text(col+.04,bottom+h/2,text,va='center',fontsize=8)
        offsets={key:0. for key in positions};data=[]
        for c,a,d,b,n in sorted(links,key=lambda v:(v[0],v[1],positions[(v[2],v[3])][1])):
            x,y,_=positions[(c,a)];xx,yy,_=positions[(d,b)];y+=offsets[(c,a)];yy+=offsets[(d,b)];width=n*scale
            # Incoming and outgoing offsets are independent at intermediate nodes.
            outgoing_key=(c,a,'out');incoming_key=(d,b,'in')
            y=positions[(c,a)][1]+offsets.get(outgoing_key,0);yy=positions[(d,b)][1]+offsets.get(incoming_key,0)
            offsets[outgoing_key]=offsets.get(outgoing_key,0)+width;offsets[incoming_key]=offsets.get(incoming_key,0)+width
            vertices=[(x+.025,y),(x+.45,y),(xx-.45,yy),(xx-.025,yy),(xx-.025,yy+width),(xx-.45,yy+width),(x+.45,y+width),(x+.025,y+width),(x+.025,y)]
            codes=[Path.MOVETO,Path.CURVE4,Path.CURVE4,Path.CURVE4,Path.LINETO,Path.CURVE4,Path.CURVE4,Path.CURVE4,Path.CLOSEPOLY]
            ax.add_patch(PathPatch(Path(vertices,codes),color=COLORS[c],alpha=.18,lw=0));data.append({'source_stage':c,'source':a,'target_stage':d,'target':b,'F_count':n})
        ax.set(xlim=(-.2,3.7),ylim=(0,1.1),title='F-class flow: valid windows to independent roles (outer fold 0)');ax.axis('off')
        self.save(3,fig,data,[ARTIFACTS/'data_audit/class_flow.csv',protocol_path],'Ribbon widths are proportional to F counts. Original holdout remains unused; V2 fold 0 roles partition all 429 development F beats.',{'protocol':'nsvf','fold':0})
        roles=['policy_train','policy_validation','calibration','outer_evaluation'];groups=sorted(patients.patient_group);matrix=np.zeros((len(groups),5));data=[]
        for fold in protocol['folds']:
            for j,key in enumerate(roles):
                for group in fold['partitions'][key]:
                    matrix[groups.index(group),fold['outer_fold']]=j;data.append({'patient_group':group,'outer_fold':fold['outer_fold'],'role':key})
        fig,ax=plt.subplots(figsize=(9,12));image=ax.imshow(matrix,aspect='auto',cmap=ListedColormap(COLORS),vmin=-.5,vmax=3.5)
        ax.set(xticks=range(5),xticklabels=[f'Fold {i}' for i in range(5)],yticks=range(len(groups)),yticklabels=groups,title='Independent outer patient roles: NSVF')
        cb=fig.colorbar(image,ax=ax,ticks=range(4),shrink=.5);cb.ax.set_yticklabels(roles)
        self.save(4,fig,data,[protocol_path],'Every patient is evaluated in exactly one outer fold. Inner cross-fit training excludes validation, calibration and outer patients.',{'protocol':'nsvf'})
        data=[]
        for p in ('nsv','nsvf'):
            s=read(ARTIFACTS/'patient_splits'/f'{p}_nested_v2.json')
            for fold in s['folds']:
                for role in roles:
                    for c,n in zip(s['classes'],fold['supports'][role]):data.append({'protocol':p,'fold':fold['outer_fold'],'role':role,'Class':c,'count':n})
        table=pd.DataFrame(data);fig,axes=plt.subplots(1,2,figsize=(12,4.5))
        for ax,p in zip(axes,('nsv','nsvf')):
            for j,c in enumerate('NSV' if p=='nsv' else 'NSVF'):
                rows=table[(table.protocol==p)&(table.role=='outer_evaluation')&(table.Class==c)]
                ax.plot(rows['fold'],rows['count'],'o-',label=c,color=COLORS[j])
            ax.set(title=p.upper()+' outer class support',xlabel='Outer fold',ylabel='Beats (log scale)',yscale='log',xticks=range(5));ax.legend()
        self.save(5,fig,data,[ARTIFACTS/'patient_splits'/f'{p}_nested_v2.json' for p in ('nsv','nsvf')],'Natural outer class counts, with complete training/validation/calibration support in the companion CSV.')

    def finish(self):
        by_id={r['number']:r for r in self.records}
        path=ARTIFACTS/'figure_manifest_v2.csv'
        if path.exists():
            for row in pd.read_csv(path).replace({np.nan:None}).to_dict('records'):
                if row['status']=='Completed' and row['number'] not in by_id:by_id[row['number']]=row
        rows=[by_id.get(i,{'figure_id':f'V2_Fig{i:02d}','number':i,'title':title,'status':'Planned'}) for i,title in enumerate(TITLES,1)]
        pd.DataFrame(rows).to_csv(path,index=False)
        legacy=ARTIFACTS/'figure_manifest.csv'
        if legacy.exists():
            old=pd.read_csv(legacy);old=old[~old.get('figure_id',pd.Series('',index=old.index)).astype(str).str.startswith('V2_')]
            pd.concat([old,pd.DataFrame(rows)],ignore_index=True).to_csv(legacy,index=False)
        else:pd.DataFrame(rows).to_csv(legacy,index=False)
        lines=['# V7 第二轮科研图表目录','','PNG为300DPI；每张完成图均附SVG、CSV、JSON与原始来源哈希。','']
        lines += [f"- {r['figure_id']}：{r['title']} — {r['status']}" for r in rows]
        (ROOT/'docs/rl_agent/FIGURE_CATALOG.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--stage',choices=['audit'],default='audit');args=parser.parse_args()
    figures=Figures();figures.audit();figures.finish()
