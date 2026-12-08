"""Create round-two figures only from completed, hashed research artifacts."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from ..common import ROOT, ARTIFACTS, read
from .evaluate_nested import read_predictions
from .plot_formal_research import Figures, TITLES


def read_csv(path):
    try: return pd.read_csv(path)
    except (OSError, pd.errors.EmptyDataError, pd.errors.ParserError): return pd.DataFrame()


def files(pattern): return sorted(ROOT.glob(pattern))


def read_json(path):
    try: return read(Path(path))
    except (OSError, ValueError, json.JSONDecodeError): return None


def save(figures, number, rows, sources, draw, caption, config=None, size=(9, 5)):
    sources = list(dict.fromkeys(Path(p) for p in sources if p and Path(p).is_file()))
    if not rows or not sources: return False
    frame = pd.DataFrame(rows).replace([np.inf, -np.inf], np.nan)
    if frame.empty: return False
    fig, ax = plt.subplots(figsize=size)
    draw(ax, frame)
    if ax in fig.axes:
        ax.set_title(TITLES[number - 1])
        fig.tight_layout()
    else:
        fig.suptitle(TITLES[number - 1], y=.995)
    ax.spines['top'].set_visible(False); ax.spines['right'].set_visible(False)
    figures.save(number, fig, frame.to_dict('records'), sources, caption, config or {})
    return True


def bar(ax, d, x, y, hue=None, rotate=35):
    labels = sorted(d[x].dropna().astype(str).unique())
    hues = sorted(d[hue].dropna().astype(str).unique()) if hue else [None]
    width = .8 / max(1, len(hues)); loc = np.arange(len(labels))
    for j, value in enumerate(hues):
        vals=[]
        for label in labels:
            part=d[d[x].astype(str)==label]
            if hue: part=part[part[hue].astype(str)==value]
            vals.append(float(pd.to_numeric(part[y],errors='coerce').mean()) if len(part) else np.nan)
        ax.bar(loc+(j-(len(hues)-1)/2)*width, vals, width, label=str(value) if hue else None)
    ax.set_xticks(loc, labels, rotation=rotate, ha='right'); ax.set_ylabel(y.replace('_',' '))
    if hue: ax.legend(frameon=False,fontsize=8)


def line(ax, d, x, y, hue):
    for name, part in d.groupby(hue):
        part=part.sort_values(x); ax.plot(part[x],part[y],marker='o',ms=3,label=str(name))
    ax.set_xlabel(x.replace('_',' ')); ax.set_ylabel(y.replace('_',' ')); ax.legend(frameon=False,fontsize=8)


def heat(ax, d, row, col, val, annotate=False):
    p=d.pivot_table(index=row,columns=col,values=val,aggfunc='mean'); a=p.to_numpy(float)
    im=ax.imshow(a,aspect='auto',cmap='viridis'); ax.set_xticks(range(len(p.columns)),p.columns.astype(str),rotation=45,ha='right')
    ax.set_yticks(range(len(p.index)),p.index.astype(str)); plt.colorbar(im,ax=ax,shrink=.8)
    if annotate and a.size<220:
        for i in range(a.shape[0]):
            for j in range(a.shape[1]):
                if np.isfinite(a[i,j]): ax.text(j,i,f'{a[i,j]:.2f}',ha='center',va='center',fontsize=6)


METHOD_LABELS = {
    'B01_LR':'B01 LR', 'B02_RF':'B02 RF', 'B03_CNN':'B03 CNN', 'B04_Fusion':'B04 Fusion',
    'B05_Ensemble':'B05 Ensemble', 'B06_AllTools':'B06 All tools', 'B07_Random':'B07 Random',
    'B08_Rule':'B08 Rule', 'B09_Greedy':'B09 Greedy', 'B10_Supervised':'B10 Supervised',
    'M_dqn':'M01 DQN', 'M_double_dqn':'M02 Double DQN', 'M_qr_dqn':'M03 QR-DQN',
    'M_cvar_qr_dqn':'M04 CVaR QR-DQN', 'M_dueling_double_dqn':'Dueling Double DQN',
    'R01_Expected':'R01 Expected', 'R02_FullInformation':'R02 Full information',
}


def protocol_method_bars(ax, d, value, ylabel):
    fig=ax.figure; ax.remove()
    protocols=[p for p in ('nsv','nsvf') if p in set(d.protocol.astype(str))]
    if not protocols: protocols=sorted(d.protocol.astype(str).unique())
    axes=fig.subplots(1,len(protocols),sharex=True,squeeze=False)[0]
    for panel,protocol in zip(axes,protocols):
        part=d[d.protocol.astype(str)==protocol].copy()
        part['label']=part.method.map(METHOD_LABELS).fillna(part.method.astype(str))
        part=part.groupby('label',as_index=False)[value].mean().sort_values(value)
        panel.barh(part.label,part[value],color='#2563EB')
        panel.set_title(protocol.upper()); panel.set_xlabel(ylabel); panel.grid(axis='x',alpha=.2)
        panel.tick_params(axis='y',labelsize=8)
    fig.set_size_inches(max(10,5.4*len(protocols)),max(8,0.36*max(len(d.method.unique()),12)))
    fig.tight_layout(rect=(0,0,1,.97))


def transition_facets(ax, d, actions):
    fig=ax.figure; ax.remove()
    classes=[c for c in ('N','S','V','F') if c in set(d['class'].astype(str))]
    axes=fig.subplots(2,2,squeeze=False)
    vmax=max(float(pd.to_numeric(d.probability,errors='coerce').max()),1e-9)
    short=['CNN','RF','LR','RR','Fusion','Quality','Morph','Accept','Abstain']
    image=None
    for panel,klass in zip(axes.flat,classes):
        part=d[d['class'].astype(str)==klass]
        pivot=part.pivot_table(index='from',columns='to',values='probability',aggfunc='mean').reindex(index=actions,columns=actions,fill_value=0)
        image=panel.imshow(pivot.to_numpy(float),vmin=0,vmax=vmax,cmap='viridis',aspect='equal')
        panel.set_title(f'True class {klass}'); panel.set_xticks(range(9),short,rotation=45,ha='right',fontsize=7)
        panel.set_yticks(range(9),short,fontsize=7)
        panel.set_xlabel('Next action'); panel.set_ylabel('Current action')
    fig.set_size_inches(13,10); fig.subplots_adjust(left=.08,right=.88,bottom=.10,top=.90,wspace=.30,hspace=.30)
    colorbar_ax=fig.add_axes([.91,.20,.018,.60])
    fig.colorbar(image,cax=colorbar_ax,label='Mean row-normalized transition probability')


def path_frequency_bars(ax, d):
    fig=ax.figure; ax.remove(); d=d.copy()
    labels={'RUN_CNN':'CNN','RUN_RF':'RF','RUN_LR':'LR','ANALYZE_RR':'RR','RUN_FUSION':'Fusion',
            'CHECK_QUALITY':'Quality','ANALYZE_MORPHOLOGY':'Morph','ACCEPT':'Accept','ABSTAIN':'Abstain'}
    def shorten(path):
        return ' → '.join(labels.get(token,token) for token in str(path).split(' → '))
    d['short_path']=d.path.map(shorten)
    d['share']=d['count']/d.groupby('policy')['count'].transform('sum').clip(lower=1)
    d=d.sort_values('share',ascending=False).groupby('policy',as_index=False).head(6)
    pivot=d.pivot_table(index='short_path',columns='policy',values='share',aggfunc='sum',fill_value=0)
    pivot=pivot.loc[pivot.max(axis=1).sort_values().index]
    axes=fig.subplots(1,1)
    pivot.plot.barh(ax=axes,width=.82,alpha=.9)
    axes.set_xlabel('Share of evaluated heartbeats'); axes.set_ylabel('Observed action path')
    axes.legend(title='Policy',frameon=False,fontsize=8); axes.grid(axis='x',alpha=.2)
    axes.tick_params(axis='y',labelsize=8)
    fig.set_size_inches(12,max(7,.42*len(pivot)))
    fig.tight_layout(rect=(0,0,1,.97))


def robustness_facets(ax, d):
    fig=ax.figure; ax.remove()
    protocols=[p for p in ('nsv','nsvf') if p in set(d.protocol.astype(str))]
    methods=sorted(d.method.astype(str).unique())
    perturbations=sorted(d.perturbation.astype(str).unique())
    axes=fig.subplots(len(perturbations),len(protocols),sharex=True,sharey=True,squeeze=False)
    colors=plt.get_cmap('tab10')(np.linspace(0,1,max(1,len(methods))))
    for col,protocol in enumerate(protocols):
        for row,perturbation in enumerate(perturbations):
            panel=axes[row,col]; subset=d[(d.protocol.astype(str)==protocol)&(d.perturbation.astype(str)==perturbation)]
            for color,method in zip(colors,methods):
                line=subset[subset.method.astype(str)==method].groupby('strength',as_index=False).macro_f1.mean().sort_values('strength')
                if not line.empty: panel.plot(line.strength,line.macro_f1,marker='o',ms=2.5,lw=1.2,color=color,label=method)
            if row==0: panel.set_title(protocol.upper())
            if col==0: panel.set_ylabel(f'{perturbation}\nMacro F1')
            if row==len(perturbations)-1: panel.set_xlabel('Perturbation strength')
            panel.grid(alpha=.18)
    handles,labels=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='upper center',ncol=min(len(methods),7),frameon=False,bbox_to_anchor=(.5,.965),fontsize=8)
    fig.set_size_inches(max(10,5*len(protocols)),max(11,1.7*len(perturbations)))
    fig.tight_layout(rect=(0,0,1,.925))


def cost_shift_facets(ax, d):
    fig=ax.figure; ax.remove()
    protocols=[p for p in ('nsv','nsvf') if p in set(d.protocol.astype(str))]
    groups=sorted(d.group.astype(str).unique()); tools=sorted(d.tool.astype(str).unique())
    axes=fig.subplots(len(groups),len(protocols),sharex=True,sharey=True,squeeze=False)
    colors=plt.get_cmap('Dark2')(np.linspace(0,1,max(1,len(tools))))
    for col,protocol in enumerate(protocols):
        for row,group in enumerate(groups):
            panel=axes[row,col]; subset=d[(d.protocol.astype(str)==protocol)&(d.group.astype(str)==group)]
            for color,tool in zip(colors,tools):
                line=subset[subset.tool.astype(str)==tool].groupby('multiplier',as_index=False).mean_reward.mean().sort_values('multiplier')
                if not line.empty: panel.plot(line.multiplier,line.mean_reward,marker='o',ms=3,lw=1.3,color=color,label=tool)
            if row==0: panel.set_title(protocol.upper())
            if col==0: panel.set_ylabel(f'{group}\nMean reward')
            if row==len(groups)-1: panel.set_xlabel('Tool-cost multiplier')
            panel.grid(alpha=.18)
    handles,labels=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='upper center',ncol=max(1,len(tools)),frameon=False,bbox_to_anchor=(.5,.995),fontsize=8)
    fig.set_size_inches(max(10,5*len(protocols)),max(8,1.6*len(groups)))
    fig.tight_layout(rect=(0,0,1,.94))


def cka_heatmap(ax, d):
    fig=ax.figure; ax.remove(); d=d.copy()
    left,right=d.pair.astype(str).str.split(' vs ',n=1,expand=True).T.values
    d['policy_a']=left; d['policy_b']=right
    labels=sorted(set(d.policy_a)|set(d.policy_b)); matrix=pd.DataFrame(np.eye(len(labels)),index=labels,columns=labels)
    for row in d.itertuples(): matrix.loc[row.policy_a,row.policy_b]=row.cka; matrix.loc[row.policy_b,row.policy_a]=row.cka
    short=[x.replace('_seed42','').replace('_','\n') for x in labels]
    image=fig.subplots(1,1).imshow(matrix.to_numpy(float),vmin=0,vmax=1,cmap='viridis',aspect='equal')
    panel=fig.axes[-1]; panel.set_xticks(range(len(labels)),short,rotation=45,ha='right',fontsize=7); panel.set_yticks(range(len(labels)),short,fontsize=7)
    panel.set_title('Policy-pair representation similarity'); fig.colorbar(image,ax=panel,shrink=.8,label='Linear CKA'); fig.set_size_inches(max(9,.55*len(labels)),max(8,.5*len(labels)))
    fig.tight_layout(rect=(0,0,1,.97))


def histories(algorithm, metric):
    rows=[]; sources=[]
    for path in files(f'results/rl_agent/nested_v2/*/fold*/runs/{algorithm}_seed*/history.json'):
        h=read_json(path)
        if not isinstance(h,list): continue
        protocol=path.parts[-5]
        for item in h:
            value=item.get(metric) if metric in ('episode_reward','epsilon','q_loss') else item.get('validation',{}).get(metric)
            if value is not None: rows.append({'protocol':protocol,'step':item.get('step'),'value':value})
        sources.append(path)
    return rows,sources


def main():
    titles={13:'Observed outer-policy action distribution',33:'Observed decision-path frequency'}
    # These two names describe the actual evidence source more precisely than the initial outline.
    TITLES[13]=titles[13]; TITLES[32]=titles[33]
    f=Figures(); f.audit()
    main_file=ARTIFACTS/'formal_summary/method_outer_seed.csv'; main=read_csv(main_file)
    if main.empty: f.finish(); return
    for col in ('outer_fold','seed','sample_count','patient_count','F_support','macro_f1','balanced_accuracy',
                'forced_macro_f1','forced_balanced_accuracy','F_recall_accepted','F_coverage','coverage',
                'selective_risk','aurc','average_tool_calls','average_tool_cost','mean_reward','latency'):
        if col in main: main[col]=pd.to_numeric(main[col],errors='coerce')
    # 6–8 training reward, 9–10 optimizer diagnostics, 11–13 validation resource/risk traces.
    for n,alg,metric in [(6,'dqn','episode_reward'),(7,'double_dqn','episode_reward'),(8,'qr_dqn','episode_reward'),
                         (9,'double_dqn','q_loss'),(10,'double_dqn','epsilon'),
                         (11,'double_dqn','average_tool_calls'),(12,'double_dqn','coverage'),(13,'double_dqn','selective_risk')]:
        if n<=8: rows,src=histories(alg,metric)
        else:
            rows=[];src=[]
            for a in ('dqn','double_dqn','qr_dqn'):
                part,used=histories(a,metric);src+=used
                rows += [{**r,'series':a+'/'+r['protocol']} for r in part]
        if rows:
            d=pd.DataFrame(rows).dropna(); group='protocol' if n<=8 else 'series'
            d=d.groupby([group,'step'])['value'].mean().reset_index()
            save(f,n,d.to_dict('records'),src,lambda ax,x,g=group:line(ax,x,'step','value',g),
                 'Recorded checkpoint history; all prespecified folds/seeds pooled by protocol or algorithm. Validation traces use development patients only.')
    # Main patient-held-out evaluation summaries.
    metric_map={15:'macro_f1',16:'balanced_accuracy',18:'F_recall_accepted',19:'F_coverage',21:'aurc'}
    for n,col in metric_map.items():
        if col not in main: continue
        d=main.groupby(['protocol','method'])[col].mean().reset_index();d['series']=d.protocol+'/'+d.method
        save(f,n,d.to_dict('records'),[main_file],lambda ax,x:protocol_method_bars(ax,x,col,col.replace('_',' ')),
             f'{col} averaged over registered outer folds and seeds; each point derives from outer-patient predictions.')
    # Per-class recall from nested metric records.
    cls=[];src=[]
    for path in files('results/rl_agent/nested_v2/nsvf/fold*/evaluation/M_*/metrics.json'):
        obj=read_json(path)
        if not obj: continue
        for label,m in obj.get('native',{}).get('per_class',{}).items():
            if m.get('recall') is not None: cls.append({'method':obj.get('method'),'class':label,'recall':m['recall']})
        src.append(path)
    if cls:
        d=pd.DataFrame(cls).groupby(['method','class']).recall.mean().reset_index()
        d=d[d.method.isin(['M_dqn','M_double_dqn','M_qr_dqn','M_cvar_qr_dqn'])]
        if not d.empty: save(f,17,d.to_dict('records'),src,lambda ax,x:bar(ax,x,'class','recall','method',0),'NSVF accepted-decision per-class recall averaged over held-out folds and seeds.')
    # Primary prediction traces supply action counts, tool use, and path frequencies.
    names=['RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY','ACCEPT','ABSTAIN']
    methods=['M_dqn_seed42','M_double_dqn_seed42','M_qr_dqn_seed42','M_cvar_qr_dqn_seed42']; counts={x:0 for x in names}; path_rows={}; src=[]
    for fold in range(5):
        for method in methods:
            folder=ARTIFACTS/'nested_v2'/'nsvf'/f'fold{fold}'/'evaluation'/method
            try: preds=read_predictions(folder)
            except (OSError,ValueError,json.JSONDecodeError): continue
            if not preds: continue
            src.append(folder/'predictions.json.gz')
            for row in preds:
                sequence=row.get('path',[])
                for action in sequence:
                    if action in counts: counts[action]+=1
                key=(method,' → '.join(sequence) or 'no action');path_rows[key]=path_rows.get(key,0)+1
    if counts:
        rows=[{'action':k,'count':v} for k,v in counts.items()]
        save(f,14,rows,src,lambda ax,d:bar(ax,d,'action','count',rotate=40),'Action frequencies in actual NSVF outer trajectories, four learned seed-42 policies; includes terminal decisions.')
    if path_rows:
        rows=[{'policy':k[0],'path':k[1],'count':v} for k,v in path_rows.items()]
        d=pd.DataFrame(rows)
        save(f,33,d.to_dict('records'),src,path_frequency_bars,'Most frequent complete decision paths observed on held-out NSVF outer patients; bars show within-policy proportions.')
    # Risk/coverage calibration operating points and F1/coverage abstention tradeoff.
    op=[];opsrc=[]
    for path in files('results/rl_agent/nested_v2/nsvf/fold*/evaluation/M_*/metrics.json'):
        obj=read_json(path)
        if not obj or obj.get('seed')!=42: continue
        for p in obj.get('operating_points',[]):
            m=p.get('metrics',{})
            if p.get('type')=='fixed_calibration_coverage' and m:
                op.append({'method':obj.get('method'),'target':p.get('target'),'coverage':m.get('coverage'),
                           'risk':m.get('selective_risk'),'macro_f1':m.get('macro_f1')})
        opsrc.append(path)
    if op:
        d=pd.DataFrame(op).dropna(subset=['coverage','risk'])
        d=d.groupby(['method','target'],as_index=False)[['coverage','risk','macro_f1']].mean()
        save(f,20,d.to_dict('records'),opsrc,lambda ax,x:line(ax,x,'coverage','risk','method'),'Calibration-selected thresholds; outer acquisition paths were rerun and are not assumed fixed.')
        save(f,29,d.dropna(subset=['macro_f1']).to_dict('records'),opsrc,lambda ax,x:line(ax,x,'coverage','macro_f1','method'),'Outer Macro F1 versus achieved coverage; thresholds were chosen on independent calibration patients.')
    # Cost/performance and patient-level behavior.
    if {'average_tool_cost','macro_f1'}<=set(main.columns):
        d=main.dropna(subset=['average_tool_cost','macro_f1']).copy();d['series']=d.protocol+'/'+d.method
        save(f,22,d.to_dict('records'),[main_file],lambda ax,x:(ax.scatter(x.average_tool_cost,x.macro_f1,s=16,alpha=.55),ax.set_xlabel('Mean tool cost'),ax.set_ylabel('Macro F1')),'Each point is one registered outer-fold/seed result.')
    patients_file=ARTIFACTS/'formal_summary/patient_results.csv';patients=read_csv(patients_file)
    if not patients.empty:
        patients=patients[patients.protocol=='nsvf'];chosen=patients[patients.method.isin(['M_double_dqn','M_qr_dqn','M_dqn'])]
        if not chosen.empty:
            save(f,23,chosen.to_dict('records'),[patients_file],lambda ax,x:bar(ax,x,'patient','average_reward','method',75),'Per-patient held-out average reward for registered learned policies; one held-out fold per patient.')
            d=chosen.groupby(['patient','method']).macro_f1.mean().reset_index()
            save(f,47,d.to_dict('records'),[patients_file],lambda ax,x:bar(ax,x,'patient','macro_f1','method',75),'Patient-level Macro F1; patients are the unit of display, not individual beats.')
    d=main.groupby(['protocol','method']).average_tool_calls.mean().reset_index()
    save(f,24,d.to_dict('records'),[main_file],lambda ax,x:protocol_method_bars(ax,x,'average_tool_calls','Calls per heartbeat'),'Mean acquisition-tool calls per outer heartbeat, averaged across held-out folds and seeds.')
    # Ablations: independent retraining, natural outer metrics.
    rows=[];src=[]
    for path in files('results/rl_agent/ablations_v2/*/fold*/**/evaluation/metrics.json'):
        o=read_json(path)
        if o and o.get('status')=='Completed':
            rows.append({'method':o.get('method'),'Macro F1':o.get('macro_f1'),'Balanced accuracy':o.get('balanced_accuracy'),
                         'F recall':o.get('F_recall_accepted'),'Coverage':o.get('coverage'),'Mean cost':o.get('average_tool_cost')});src.append(path)
    if rows:
        d=pd.DataFrame(rows).groupby('method').mean(numeric_only=True).reset_index().melt(id_vars='method',var_name='metric',value_name='value')
        save(f,25,d.to_dict('records'),src,lambda ax,x:heat(ax,x,'method','metric','value',True),'Outer metrics for independently retrained ablations; paired post-hoc masks are not included.')
    # Reward and acquisition-cost sensitivity, across all prespecified folds.
    sens=[];src=[]
    for path in files('results/rl_agent/reward_sensitivity_v2/*/fold*/**/evaluation/metrics.json'):
        o=read_json(path);folder=path.parents[1];cfg=read_json(folder/'development_metrics.json') or {}
        if not o: continue
        name=folder.name.rsplit('_seed',1)[0];r=cfg.get('reward',{})
        sens.append({'variant':name,'error_penalty':r.get('incorrect'),'abstention_reward':r.get('abstention'),
                     'cost_lambda':r.get('cost_lambda'),'macro_f1':o.get('macro_f1'),'coverage':o.get('coverage'),
                     'selective_risk':o.get('selective_risk'),'mean_cost':o.get('average_tool_cost')})
        src.append(path)
        if (folder/'development_metrics.json').exists():src.append(folder/'development_metrics.json')
    if sens:
        s=pd.DataFrame(sens)
        for n,x,title,prefix in [(26,'error_penalty','Incorrect-decision penalty','alpha_'),(27,'abstention_reward','Abstention reward','beta_'),(28,'cost_lambda','Acquisition-cost penalty','lambda_')]:
            d=s[s.variant.str.startswith(prefix)].dropna(subset=[x,'macro_f1']).groupby(x).agg(macro_f1=('macro_f1','mean'),coverage=('coverage','mean')).reset_index()
            if not d.empty: save(f,n,d.to_dict('records'),src,lambda ax,z,col=x:(ax.plot(z[col],z.macro_f1,'o-',label='Macro F1'),ax.plot(z[col],z.coverage,'s--',label='Coverage'),ax.set_xlabel(title),ax.legend(frameon=False)),f'Prespecified one-factor sweep, independently trained and evaluated on natural outer patients; no outer metric selected the setting.')
    # Risk-sensitive policy evaluation.
    risk=[];rsrc=files('results/rl_agent/risk_sensitive_v2/*/summary.json')
    for path in rsrc:
        o=read_json(path)
        if o and o.get('status')=='Completed':risk+=o.get('rows',[])
    if risk:
        d=pd.DataFrame(risk).dropna(subset=['mean_reward'])
        if not d.empty:
            d['series']=d.risk.astype(str)+'/'+d.scope.astype(str)
            d=d.groupby(['series','tau'],as_index=False).mean(numeric_only=True)
            save(f,30,d.to_dict('records'),rsrc,lambda ax,x:line(ax,x,'tau','mean_reward','series'),'Outer risk-sensitive evaluation; inference-only risk settings and trained CVaR policies are kept as separate series.')
    # Action transitions and within-class transitions.
    trans=[];tsrc=[];actions=['RUN_CNN','RUN_RF','RUN_LR','ANALYZE_RR','RUN_FUSION','CHECK_QUALITY','ANALYZE_MORPHOLOGY','ACCEPT','ABSTAIN']
    for path in files('results/rl_agent/policy_consistency_v2/nsvf/fold*/double_dqn_seed42_transitions.json'):
        o=read_json(path)
        if not o:continue
        a=o.get('actions',actions);m=np.asarray(o.get('counts',[]));tsrc.append(path)
        if m.shape==(len(a),len(a)):
            trans += [{'from':a[i],'to':a[j],'count':int(m[i,j])} for i in range(len(a)) for j in range(len(a)) if m[i,j]>0]
    if trans:
        d=pd.DataFrame(trans).groupby(['from','to'],as_index=False).agg(count=('count','sum'))
        save(f,31,d.to_dict('records'),tsrc,lambda ax,x:heat(ax,x,'from','to','count',True),'Observed action-to-action counts from held-out outer Double DQN trajectories.')
    cond=[];cs=[]
    for path in files('results/rl_agent/policy_consistency_v2/nsvf/fold*/conditional_transitions.json'):
        o=read_json(path)
        if not o:continue
        cs.append(path)
        for policy in o.get('rows',[]):
            if policy.get('policy') not in ('double_dqn_seed42','M_double_dqn_seed42'):continue
            for klass,matrix in policy.get('conditions',{}).get('class',{}).items():
                a=np.asarray(matrix)
                if a.shape!=(9,9):continue
                for i in range(9):
                    den=a[i].sum()
                    if den:
                        for j in range(9):
                            cond.append({'class':klass,'from':actions[i],'to':actions[j],'probability':a[i,j]/den})
    if cond:
        d=pd.DataFrame(cond).groupby(['class','from','to']).probability.mean().reset_index()
        save(f,32,d.to_dict('records'),cs,lambda ax,x:transition_facets(ax,x,actions),'Within-class action-transition probabilities, row-normalized within each fold before averaging; zero transitions are retained.')
    # Behavioral agreement and representation analysis.
    agree=[];asrc=[]
    for path in files('results/rl_agent/policy_consistency_v2/nsvf/fold*/agreement.csv'):
        d=read_csv(path)
        if not d.empty:agree+=d.to_dict('records');asrc.append(path)
    if agree:
        d=pd.DataFrame(agree);d['pair']=d.policy_a.astype(str)+' vs '+d.policy_b.astype(str)
        d=d[d.pair.str.contains('double_dqn_seed42|qr_dqn_seed42|dqn_seed42',regex=True)]
        if d.empty:d=pd.DataFrame(agree);d['pair']=d.policy_a.astype(str)+' vs '+d.policy_b.astype(str)
        d=d.groupby('pair')[['top1_agreement','full_outer_path_exact_agreement']].mean().reset_index().melt(id_vars='pair',var_name='agreement',value_name='value')
        save(f,34,d.to_dict('records'),asrc,lambda ax,x:bar(ax,x,'pair','value','agreement',75),'Action and exact decision-path agreement on identical legal held-out patient states.')
    sims=[];ssrc=[]
    for path in files('results/rl_agent/representation_v2/nsvf/fold*/similarity.json'):
        o=read_json(path)
        if o:sims += o.get('rows',[]);ssrc.append(path)
    if sims:
        d=pd.DataFrame(sims);d['pair']=d.policy_a.astype(str)+' vs '+d.policy_b.astype(str);d=d.groupby('pair').cka.mean().reset_index()
        save(f,35,d.to_dict('records'),ssrc,cka_heatmap,'Linear CKA of learned hidden representations on the fixed descriptive state sample, mean across folds.')
    pca=[];psrc=[]
    for path in files('results/rl_agent/representation_v2/nsvf/fold*/double_dqn_seed42_PCA.csv'):
        d=read_csv(path)
        if not d.empty:
            d=d[d.role==1].copy();d['class']=d.label.map({0:'N',1:'S',2:'V',3:'F'});pca+=d.to_dict('records');psrc.append(path)
    if pca:
        d=pd.DataFrame(pca).groupby(['patient','class'],as_index=False)[['PC1','PC2']].mean()
        save(f,36,d.to_dict('records'),psrc,lambda ax,x:([(ax.scatter(g.PC1,g.PC2,s=15,alpha=.5,label=str(k))) for k,g in x.groupby('class')],ax.set_xlabel('PC1'),ax.set_ylabel('PC2'),ax.legend(frameon=False)),'PCA fit on policy-training-patient states; points show held-out outer-patient representations.')
    probes=[];prsrc=[]
    for path in files('results/rl_agent/representation_v2/nsvf/fold*/probe_results.json'):
        o=read_json(path)
        if o:
            probes += [r for r in o.get('rows',[]) if r.get('layer')=='h2' and r.get('policy') in ('double_dqn_seed42','qr_dqn_seed42','dqn_seed42')];prsrc.append(path)
    if probes:
        d=pd.DataFrame(probes);value='auroc' if d.auroc.notna().any() else 'r2';d=d.dropna(subset=[value]);d['probe']=d.policy+'/'+d.concept
        if not d.empty:d=d.groupby(['probe','policy'])[value].mean().reset_index();save(f,37,d.to_dict('records'),prsrc,lambda ax,x:bar(ax,x,'probe',value,'policy',75),'Patient-independent outer probes of prespecified state concepts; decodability does not establish agent understanding.')
    # Interventions: concept, random controls, and dose response.
    iv=[];isrc=[]
    for path in files('results/rl_agent/intervention_v2/nsvf/fold*/summary.json'):
        o=read_json(path)
        if o:iv += o.get('rows',[]);isrc.append(path)
    if iv:
        d=pd.DataFrame(iv);d=d[d.status=='Completed'];d['reward_delta']=pd.to_numeric(d.reward_delta,errors='coerce')
        target=d[(d['mode']=='projection')|((d['mode']=='activation')&(d.dose==1.))]
        if not target.empty:save(f,38,target.to_dict('records'),isrc,lambda ax,x:bar(ax,x,'policy','reward_delta','mode',35),'Prespecified RR-concept hidden projection and +1 SD activation on natural outer patients.')
        controls=d[d['mode'].isin(['random_projection','equal_norm_projection','random_activation'])]
        if not controls.empty:controls=controls.groupby(['mode','random_control']).reward_delta.mean().reset_index();save(f,39,controls.to_dict('records'),isrc,lambda ax,x:bar(ax,x,'random_control','reward_delta','mode',0),'Random/equal-norm control interventions averaged over registered folds; these are functional controls, not causal medical evidence.')
        dose=d[d['mode']=='activation'].groupby('dose').agg(reward_delta=('reward_delta','mean'),action_change=('action_change_rate_common_states','mean')).reset_index()
        if not dose.empty:save(f,40,dose.to_dict('records'),isrc,lambda ax,x:(ax.plot(x.dose,x.reward_delta,'o-',label='Reward delta'),ax.plot(x.dose,x.action_change,'s--',label='Action change'),ax.set_xlabel('Target direction dose (training SD)'),ax.legend(frameon=False)),'Hidden-state activation dose response on natural outer patients.')
    # INCART transfer, adaptation, robustness and tool-cost shift.
    ext_src=files('results/rl_agent/external_v2/*/summary.json');ext=[]
    for path in ext_src:
        o=read_json(path)
        if o and o.get('status')=='Completed':ext+=o.get('rows',[])
    if ext:
        d=pd.DataFrame(ext);d['group']=d.get('group',d.get('method'))
        for c in ('macro_f1','labels_per_class_cap','interaction_steps'):
            if c in d:d[c]=pd.to_numeric(d[c],errors='coerce')
        if 'macro_f1' in d:
            save(f,41,d.to_dict('records'),ext_src,lambda ax,x:bar(ax,x,'group','macro_f1','base_mode',35),'INCART outer-patient classification results; frozen and adapted transfer roles remain separate.')
            zero=d[d.group.isin(['T01','T02'])]
            if not zero.empty:save(f,42,zero.to_dict('records'),ext_src,lambda ax,x:bar(ax,x,'group','macro_f1','base_mode',0),'Zero-label external transfer references on untouched INCART patients.')
            few=d[(d.labels_per_class_cap.fillna(0)>0)&d.group.isin(['T03','T04'])]
            if not few.empty:
                few=few.copy();few['setting']=few.protocol.astype(str)+'/'+few.group.astype(str)+'/'+few.interaction_steps.fillna(0).astype(int).astype(str)
                save(f,43,few.to_dict('records'),ext_src,lambda ax,x:line(ax,x,'labels_per_class_cap','macro_f1','setting'),'Prespecified labeled-target adaptation curves, evaluated on untouched INCART patients.')
            scratch=d[d.group.isin(['T03','T04','T05'])]
            if not scratch.empty:save(f,44,scratch.to_dict('records'),ext_src,lambda ax,x:bar(ax,x,'group','macro_f1','labels_per_class_cap',0),'Scratch reference compared with frozen-classifier and fine-tuned policies at registered target label caps.')
    robust_src=files('results/rl_agent/robustness_v2/*/summary.json');rob=[]
    for path in robust_src:
        o=read_json(path)
        if o and o.get('status')=='Completed':rob+=o.get('rows',[])
    if rob:
        d=pd.DataFrame(rob);d['setting']=d.protocol.astype(str)+'/'+d.perturbation.astype(str)+'/'+d.method.astype(str)
        save(f,45,d.to_dict('records'),robust_src,robustness_facets,'Perturbations applied to untouched external waveforms before recomputing evidence and policy trajectories.')
    cost_src=files('results/rl_agent/cost_shift_v2/*/summary.json');cost=[]
    for path in cost_src:
        o=read_json(path)
        if o and o.get('status')=='Completed':cost+=o.get('rows',[])
    if cost:
        d=pd.DataFrame(cost);d['setting']=d.protocol.astype(str)+'/'+d.group.astype(str)+'/'+d.tool.astype(str)
        save(f,46,d.to_dict('records'),cost_src,cost_shift_facets,'External-patient response to prespecified acquisition-cost shifts across visible, blind, fine-tuned and scratch arms.')
    f.finish()


if __name__=='__main__': main()
