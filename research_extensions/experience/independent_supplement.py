"""Bounded source-seed/stage supplement. Failed requests are never scientific zeroes."""
from pathlib import Path
from collections import Counter
from concurrent.futures import ThreadPoolExecutor,as_completed
import hashlib
import json
import os
import time

import numpy as np
import torch

from .common import BASE,read,save,jsonl,provenance,digest
from .discovery import discover
from .independent import functional_agreement
from .data import load_rows
from .policies import DQN
from .verification import validate

STAGES=['random','early','middle','late']


def fingerprint(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def extract_task(name,data,output,rounds):
    try:
        candidates=discover(data,output/name,name,rounds)
        actual=read(output/name/'status.json',{})
        if actual.get('status')!='completed':
            return name,[],{'status':actual.get('status','missing'),'candidates':None,
                            'error':actual.get('reason') or actual.get('error') or 'Extraction did not complete'}
        return name,candidates,{'status':'completed','candidates':len(candidates),'error':None}
    except Exception as exc:
        actual=read(output/name/'status.json',{})
        return name,[],{'status':'failed','candidates':None,'partial_candidates':len(read(output/name/'candidates.json',[])),
                        'error':type(exc).__name__,'upstream_error':actual.get('error'),'http_status':actual.get('http_status')}


def comparisons(items,states):
    pairs=[]
    for i,(left,a) in enumerate(items.items()):
        for right,b in list(items.items())[i+1:]:
            ls,lt=left.split('-');rs,rt=right.split('-')
            pairs.append({'left':left,'right':right,'same_stage':lt==rt,'same_seed':ls==rs,
                          **functional_agreement(a,b,states)})
    return pairs


def run(base,output):
    base,output=Path(base),Path(output);output.mkdir(parents=True,exist_ok=True)
    cfg=read(base/'config.json');torch.set_num_threads(2)
    protocol={**cfg,'llm_rounds':6,'llm_trajectory_budget':120,'model':os.environ.get('EXPERIENCE_MODEL'),
              'purpose':'Independent source-seed/stage extraction; supplementary exploratory analysis after primary lock',
              'workers':2,'functional_state_budget':1000,'evaluation_patients_used':False,'source':str(base),
              'primary_evaluation_lock_sha256':digest(base/'evaluation_lock.json'),
              'validation_protocol':{'minimum_support':cfg['minimum_support'],'minimum_patients':3,'minimum_target_seeds':3,
                  'accuracy_and_macro_f1_margin':cfg['accuracy_margin'],'v_recall_margin':cfg['recall_margin'],
                  'bootstrap':cfg['bootstrap'],'holm_families':['accuracy','decision_cost'],
                  'primary_validation_patients_reused':True,'note':'Current stricter verifier, not a retroactive change to primary selection.'},
              'provenance':provenance()}
    old=read(output/'protocol.json')
    if old and any(old.get(k)!=protocol.get(k) for k in ['seeds','llm_rounds','llm_trajectory_budget','split_seed','model','validation_protocol']):
        raise ValueError('Independent protocol mismatch; use a separate supplement directory')
    if not old:save(output/'protocol.json',protocol)
    analysis_protocol=read(BASE/'configs/independent_analysis.json')
    old_analysis=read(output/'analysis_protocol.json')
    if old_analysis is not None and old_analysis!=analysis_protocol:raise ValueError('Functional analysis protocol changed')
    if old_analysis is None:
        save(output/'analysis_protocol.json',analysis_protocol)
        save(output/'analysis_protocol_timing.json',{'saved_time_unix':time.time(),
             'candidate_files_present':len(list(output.glob('seed*/candidates.json'))),
             'note':'Saved before this attempt starts source sampling or extraction.'})
    attempt=output/'attempts'/str(time.time_ns());attempt.mkdir(parents=True)
    save(attempt/'provenance.json',provenance());save(attempt/'previous_progress.json',read(output/'progress.json',{}))
    for path in BASE.glob('*.py'):(attempt/path.name).write_bytes(path.read_bytes())
    rng=np.random.default_rng(cfg['split_seed']);tasks=[];states=[];sampling={}
    discovery_patients=read(base/'split_manifest.json')['groups']['discovery']
    for seed in cfg['seeds']:
        traces=jsonl(base/f'trajectories_{seed}.jsonl')
        for stage in STAGES:
            candidates=[t for t in traces if t['training_stage']==stage]
            ids=rng.choice(len(candidates),min(protocol['llm_trajectory_budget'],len(candidates)),replace=False)
            sample=[candidates[int(i)] for i in ids];name=f'seed{seed}-{stage}'
            assert len(sample)==protocol['llm_trajectory_budget']
            assert {t['patient_id'] for t in sample}<=set(discovery_patients)
            tasks.append((name,sample));states.extend(s['state'] for t in sample for s in t['state_transitions'])
            sampling[name]={'seed':seed,'stage':stage,'sample_count':len(sample),'eligible_count':len(candidates),
                'trajectory_ids':[t['trajectory_id'] for t in sample],'trace_sha256':fingerprint(sample),
                'patients':dict(Counter(t['patient_id'] for t in sample)),
                'observed_actions':dict(Counter(a for t in sample for a in t['actions']))}
    if len(states)>1000:states=[states[int(i)] for i in rng.choice(len(states),1000,replace=False)]
    previous=read(output/'sampling_manifest.json')
    if previous is not None and previous!=sampling:raise ValueError('Source sample changed')
    save(output/'sampling_manifest.json',sampling);save(output/'functional_states.json',states)
    items={};status={}
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures=[executor.submit(extract_task,name,data,output,protocol['llm_rounds']) for name,data in tasks]
        for future in as_completed(futures):
            name,result,record=future.result();status[name]=record
            if record['status']=='completed':items[name]=result
            save(output/'progress.json',status);print(name,record['candidates'],record['error'] or 'complete',flush=True)
    ordered={name:items[name] for name,_ in tasks if name in items}
    pairs=comparisons(ordered,states);save(output/'functional_reproducibility.json',pairs)
    usage={k:sum(read(output/name/'status.json',{}).get('usage',{}).get(k,0) for name,_ in tasks) for k in ['prompt_tokens','completion_tokens','api_calls']}
    summary={'status':'extraction_completed_pending_validation' if len(ordered)==len(tasks) else 'incomplete',
        'model':protocol['model'],'planned_extractions':len(tasks),'completed':len(ordered),'failed':len(tasks)-len(ordered),
        'successful_candidate_count':sum(map(len,ordered.values())),'usage':usage,'functional_comparisons':len(pairs),
        'state_count':len(states),'scope':protocol['purpose'],'locked_evaluation_reopened':False}
    save(output/'summary.json',summary)
    if len(ordered)!=len(tasks):
        print('Supplement incomplete; failed cells excluded and family validation deferred.',flush=True)
        return summary
    print('All independent extractions completed; validating complete candidate family on isolated discovery/validation patients.',flush=True)
    all_candidates=[e for es in ordered.values() for e in es]
    validation_id={'candidate_sha256':fingerprint(all_candidates),'verification_sha256':digest(BASE/'verification.py'),
        'statistics_sha256':digest(BASE/'statistics.py'),'protocol':protocol['validation_protocol']}
    if read(output/'validation_identity.json')==validation_id and (output/'knowledge.json').exists():
        valid=read(output/'knowledge.json')
    else:
        rows=load_rows(base,['validation']);policies={}
        for seed in cfg['seeds']:
            p=DQN(seed+10000);p.network.load_state_dict(torch.load(base/f'target_{seed+10000}.pt',weights_only=True));policies[seed]=p
        valid=validate(all_candidates,rows['validation'],policies,discovery_patients,cfg,output)
        save(output/'validation_identity.json',validation_id)
    validated={name:[e for e in valid if e['experience_id'].startswith(name+'-') and e['validation_status']=='active'] for name in ordered}
    save(output/'validated_functional_reproducibility.json',comparisons(validated,states))
    stage_summary=[];cells=[]
    for stage in STAGES:
        selected=[e for e in valid if e['experience_id'].split('-')[1]==stage]
        active=sum(e['validation_status']=='active' for e in selected)
        stage_summary.append({'stage':stage,'completed_extractions':sum(name.endswith('-'+stage) for name in ordered),
                              'candidates':len(selected),'active':active,'validation_rate':active/len(selected) if selected else None})
    for name in ordered:
        selected=[e for e in valid if e['experience_id'].startswith(name+'-')]
        cells.append({'name':name,'candidates':len(selected),'active':sum(e['validation_status']=='active' for e in selected)})
    assert digest(base/'evaluation_lock.json')==protocol['primary_evaluation_lock_sha256']
    summary.update(status='completed',candidate_count=len(valid),active_count=sum(e['validation_status']=='active' for e in valid),
                   stages=stage_summary,cells=cells,primary_evaluation_lock_unchanged=True)
    save(output/'summary.json',summary)
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    return summary


if __name__=='__main__':
    import sys
    run(sys.argv[1],sys.argv[2])
