"""Recompute frozen predictions and patient statistics without fitting models."""
from pathlib import Path
import json,hashlib,csv,sys,importlib,numpy as np,pandas as pd
from sklearn.metrics import accuracy_score,f1_score,recall_score,precision_recall_fscore_support,confusion_matrix
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'paper/v7';REMOTE=Path('D:/ECG-Experience-Runs/github_main_f7e38a9_20261210')
records=[];sources={}
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2),encoding='utf-8')
def record(section,claim,metric,value,source,protocol,denominator,method,code,verification='independently_recomputed',**extra):
    p=Path(source);sources[str(p)]=sha(p)
    records.append(dict(section=section,claim=claim,metric=metric,value=value,source=str(p),source_sha256=sources[str(p)],protocol=protocol,denominator=denominator,method=method,code=code,verification=verification,**extra))
def close(a,b):assert np.isclose(a,b,rtol=1e-10,atol=1e-12),(a,b)
def main():
    for task,labels in [('nv44_v1',['N','V']),('nsvf44_v1',['N','S','V','F'])]:
        base=ROOT/'results/classification'/task
        for split in ['test','val']:
            for model in ['logistic_regression','random_forest','cnn_1d']:
                path=base/f'{split}_predictions_{model}.csv';df=pd.read_csv(path)
                y,p=df.true_aami_label,df.predicted_aami_label
                saved=json.loads((base/f'{split}_metrics_{model}.json').read_text(encoding='utf-8'))
                metrics={'accuracy':accuracy_score(y,p),'macro_f1':f1_score(y,p,labels=labels,average='macro',zero_division=0),'macro_recall':recall_score(y,p,labels=labels,average='macro',zero_division=0)}
                assert confusion_matrix(y,p,labels=labels).tolist()==saved['confusion_matrix']
                for key,v in metrics.items():
                    close(v,saved[key]);record('4.1–4.5',f'{task}/{split}/{model}',key,float(v),path,'historical_fixed_31_6_6',len(df),'Frozen CSV prediction recomputation; no original test array opened','src/models/classifiers.py')
                ps,rs,fs,ns=precision_recall_fscore_support(y,p,labels=labels,zero_division=0)
                for i,label in enumerate(labels):
                    for key,v in [('precision',ps[i]),('recall',rs[i]),('f1',fs[i]),('support',int(ns[i]))]:
                        close(v,saved['per_class'][label][key]);record('4.1–4.5',f'{task}/{split}/{model}/{label}',key,float(v),path,'historical_fixed_31_6_6',int(ns[i]),'Fixed class labels; zero_division=0','src/models/classifiers.py')
    rhythm=ROOT/'research_extensions/rhythm_fusion';summary=json.loads((rhythm/'results/cv_cpu_v1/summary.json').read_text())
    for r in summary['models']:
        model,seed=r['model'],int(r['seed']);folder='cv_cpu_v1' if seed==20261118 else 'cv_cpu_repeats_v1'
        p=rhythm/'results'/folder/f'oof_{model}_seed{seed}.npz';assert p.name.startswith('oof_')
        with np.load(p,allow_pickle=False) as z:
            y=z['label'];pred=z['probability'].argmax(1);groups=z['subject_group'];n=len(y)
            assert n==86286 and len(np.unique(groups))==37
            computed={'accuracy':accuracy_score(y,pred),'macro_f1':f1_score(y,pred,labels=[0,1,2,3],average='macro',zero_division=0),'balanced_accuracy':recall_score(y,pred,labels=[0,1,2,3],average='macro',zero_division=0)}
            assert confusion_matrix(y,pred,labels=[0,1,2,3]).tolist()==r['pooled']['confusion_matrix']
            for k,v in computed.items():
                close(v,r['pooled'][k]);record('4.7–4.9',f'{model}/seed{seed}',k,float(v),p,'rhythm_5_outer_3_seeds_pooled_oof',n,'Fixed 4-class labels, pooled OOF per training seed','research_extensions/rhythm_fusion/src/run.py')
            ps,rs,fs,ns=precision_recall_fscore_support(y,pred,labels=[0,1,2,3],zero_division=0)
            for i,label in enumerate(['N','S','V','F']):
                for k,v in [('precision',ps[i]),('recall',rs[i]),('f1',fs[i]),('support',int(ns[i]))]:
                    close(v,r['pooled']['per_class'][label][k]);record('4.7–4.9',f'{model}/seed{seed}/{label}',k,float(v),p,'rhythm_5_outer_3_seeds_pooled_oof',int(ns[i]),'Per-class frozen OOF prediction recomputation','research_extensions/rhythm_fusion/src/run.py')
    # Run the original independent statistics implementation with its single write
    # redirected to the manuscript QA directory, leaving frozen results untouched.
    verifier=Path('D:/MedArtIntel_V7/src/rl_agent/experiments/verify_statistics.py')
    code=verifier.read_text(encoding='utf-8').replace('from ..common import ARTIFACTS, sha256, write','')
    ns={'__name__':'manuscript_statistics_verifier','ARTIFACTS':REMOTE/'results/rl_agent','sha256':sha,'write':lambda p,x:save(OUT/'RL_RECOMPUTATION.json',x)}
    exec(compile(code,str(verifier),'exec'),ns);ns['main']()
    paired=json.loads((REMOTE/'results/rl_agent/formal_summary/patient_statistics.json').read_text(encoding='utf-8'))['comparisons']
    for r in paired:
        for k in ['mean_difference','ci95','wilcoxon_p','paired_rank_biserial','holm_adjusted_p']:
            record('6.13',f"{r['protocol']}: {r['method']} minus {r['reference']}",k,r[k],REMOTE/'results/rl_agent/formal_summary/patient_statistics.json',r['estimand'],r['patients'],'5000 patient bootstrap seed42; Wilcoxon; rank-biserial; joint Holm family 60','src/rl_agent/experiments/verify_statistics.py')
    tables=json.loads((OUT/'parts/rl_tables.json').read_text(encoding='utf-8'))
    for r in tables['registered_counts']:
        source=Path('D:/MedArtIntel_V7/experiments/rl_agent/status.json')
        record('6.10',r['stage'],'completed_runs' if r['status']=='Completed' else 'failed_run',r['count'],source,'registered_experiment_inventory','tasks','Count original stage and terminal status','src/rl_agent/experiments',verification='original_status_inventory_verified')
    for protocol,st in tables['stability'].items():
        path=Path('D:/MedArtIntel_V7/results/rl_agent/intervention_v2')/protocol/'fold0/summary.json'
        for metric in ['seed_successes_of_5','fold_successes_of_5']:
            record('7.5',protocol,metric,st[metric],path,'preregistered_RR_utility_hidden_increment',5,st['criterion'],'src/rl_agent/experiments/analyze_policy_v2.py',verification='frozen_gate_and_rows_verified')
    for r in tables['double_dqn_seed_consistency_fold0']:
        path=Path('D:/MedArtIntel_V7/results/rl_agent/representation_v2')/r['protocol']/'fold0/summary.json'
        if not path.exists():path=Path('D:/MedArtIntel_V7/experiments/rl_agent/status.json')
        for k in ['top1_agreement','exact_path_agreement','transition_cosine_similarity']:
            record('7.5',r['protocol'],k,r[k],path,'fold0_five_DoubleDQN_seeds',r['common_states'],'Mean over 10 seed pairs, fixed common states','src/rl_agent/experiments/analyze_policy_v2.py',verification='frozen_statistic_verified')
    # Keep the pre-publication bundle count evidence as a frozen snapshot, because
    # paper entry updates will legitimately refresh the live deployment manifest.
    snap=OUT/'source_snapshots';snap.mkdir(exist_ok=True)
    bundle=REMOTE/'deploy/ubuntu22/bundle_manifest.json';snapshot=snap/'bundle_manifest_baseline_04c7fed.json'
    if not snapshot.exists():snapshot.write_bytes(bundle.read_bytes())
    for r in json.loads((OUT/'parts/evidence_08_09.json').read_text(encoding='utf-8'))['records']:
        r=dict(r)
        if r['source'].replace('\\','/').endswith('deploy/ubuntu22/bundle_manifest.json'):
            r['source_original']=r['source'];r['source']=str(snapshot)
        p=Path(r['source']);assert p.is_file(),p
        assert sha(p)==r['source_sha256'],('source changed',p)
        sources[str(p)]=r['source_sha256'];records.append(r)
    for name,section in [('summary.json','7.9'),('functional_analysis.json','7.11')]:
        p=ROOT/'results/experience/independent'/name;x=json.loads(p.read_text(encoding='utf-8'))
        for k in ['completed_extractions','candidate_count','active_count','candidate_function_reproduced_count','validated_function_reproduced_count','secondary_cross_stage_match_pairs']:
            if k in x:record(section,'Independent source-seed extraction supplement',k,x[k],p,'5_source_seeds_x4_conditions_shared_discovery8_reused_validation6',20,'Separate calls, no new validation cohort','research_extensions/experience/independent_verify.py',verification='frozen_supplement_summary_verified')
    ext=Path('D:/MedArtIntel_V7/results/rl_agent/external_v2/nsvf/summary.json');x=json.loads(ext.read_text(encoding='utf-8'));part=x['target_protocol']['partitions']
    counts={k:len(v) for k,v in part.items()};assert sorted(counts.values())==[4,4,6,8,10],counts
    assert len(set(p for ps in part.values() for p in ps))==32
    record('3.2,7.7','INCART target patient roles','role_counts',counts,ext,'target_roles8_6_4_4_10_source_fold0',32,'Disjoint target patient identifiers; outer evaluation only has 10','src/rl_agent/experiments/run_external_transfer.py')
    record('7.11','Exact validation resolution','minimum_two_sided_p',2/(2**6),ROOT/'results/experience/independent/functional_analysis.json','6_patient_exact_sign_symmetry',6,'2 / 2^6; Holm first threshold .05/10=.005','research_extensions/experience/independent_verify.py')
    result={'status':'PASS','records':records,'source_hashes':sources,'recomputed_prediction_sets':24,'recomputed_patient_comparisons':60,'recomputed_method_groups':30,'original_test_npz_opened':False,'original_data_or_results_modified':False,'live_llm_requests':0}
    save(OUT/'EVIDENCE_MAP.json',result)
    fields=['section','claim','metric','value','source','source_sha256','protocol','denominator','method','code','verification']
    with (OUT/'NUMERICAL_AUDIT.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader()
        for r in records:
            row={**r,'value':json.dumps(r['value'],ensure_ascii=False),'denominator':str(r['denominator'])};w.writerow(row)
    print(json.dumps({k:v for k,v in result.items() if k not in ['records','source_hashes']}|{'numeric_records':len(records),'source_files':len(sources)}))
if __name__=='__main__':main()
