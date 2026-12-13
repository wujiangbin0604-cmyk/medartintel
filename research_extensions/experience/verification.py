from __future__ import annotations
from copy import deepcopy
from time import perf_counter
import numpy as np
from .environment import ACTIONS, matches, rollout
from .memory import Candidate
from .policies import Policy
from .statistics import paired_patient_test, holm
from .common import save


class Intervention(Policy):
    def __init__(self,base,candidate):
        super().__init__('intervention',0)
        self.base,self.candidate,self.used=base,candidate,False

    def act(self,state,mask):
        a=ACTIONS.index(self.candidate['recommended_action'])
        if not self.used and mask[a] and matches(state,self.candidate['conditions']):
            self.used=True
            return a
        return self.base.act(state,mask)


def statistical_candidates(traces,limit=4):
    """Empirical action-return ranking over data-derived quantile bins; explicitly G6, not LLM."""
    from .environment import field
    proposals=[]
    fields=['quality','lr.confidence','rf.confidence','cnn.confidence','disagreement']
    for name in fields:
        values=[field(s['state'],name) for t in traces for s in t['state_transitions'] if field(s['state'],name) is not None]
        if not values: continue
        thresholds=np.unique(np.quantile(values,[.25,.5,.75]))
        for threshold in thresholds:
            for op in ['ge','le']:
                condition=[{'field':name,'op':op,'value':float(threshold)}]
                selected=[(t,s) for t in traces for s in t['state_transitions'] if matches(s['state'],condition)]
                for action in ACTIONS:
                    support=[(t,s) for t,s in selected if s['action']==action]
                    if len(support)<8 or len({t['patient_id'] for t,_ in support})<2: continue
                    score=float(np.mean([t['total_reward'] for t,_ in support]))
                    proposals.append((score,condition,action,len(support)))
    ranked=sorted(proposals,key=lambda x:x[0],reverse=True)
    selected=[]; used=set()
    for score,condition,action,n in ranked:
        signature=(condition[0]['field'],action)
        if signature in used: continue
        used.add(signature)
        candidate={'experience_type':'cost_optimization','description':f'Empirical action-return ranking on {n} discovery state visits (association only).',
                   'conditions':condition,'recommended_action':action,'alternative_actions':[],'failure_conditions':['Outside the observed quantile bin; replay validation may reject.']}
        # Use the same schema and provenance assembler as LLM candidates.
        Candidate.model_validate(candidate)
        supporting=list(dict.fromkeys(t['trajectory_id'] for t in traces for s in t['state_transitions']
                                       if s['action']==action and matches(s['state'],condition)))
        selected.append({**candidate,'experience_id':f'G6-{len(selected)+1:03}','source_policy':'traditional_statistics',
                         'source_seeds':sorted({t['seed'] for t in traces}),'version':1,'validation_status':'pending_validation',
                         'applicable_scope':{'task':['N','V'],'model_artifact_scope':'this run only'},
                         'supporting_evidence':{'sample_count':n,'sample_unit':'conditional state visits','supporting_trajectories':supporting[:50],
                                                'discovery_mean_return':score,'effect_size':None,'confidence_interval':None},
                         'expected_benefit':{},'validation_results':{}})
        if len(selected)>=limit: break
    return selected


def validate(candidates,rows,policies,discovery_patients,config,output):
    if set(discovery_patients)&{r['patient_id'] for r in rows}:
        raise ValueError('Patient leakage between discovery and validation')
    started=perf_counter(); experiences=[]
    baseline=[rollout(row,policy,seed,'validation') for seed,policy in policies.items() for row in rows]
    for candidate in candidates:
        Candidate.model_validate(candidate)
        altered=[]; matches_count=0; patient_matches=set(); seed_matches=set()
        for seed,policy in policies.items():
            for row in rows:
                wrapper=Intervention(policy,candidate)
                trace=rollout(row,wrapper,seed,'validation')
                altered.append(trace)
                if wrapper.used:
                    matches_count+=1; patient_matches.add(str(row['patient_id'])); seed_matches.add(seed)
        test=paired_patient_test(baseline,altered,config['bootstrap'],config['split_seed'])
        changed=[t for a,t in zip(baseline,altered) if a['actions']!=t['actions']]
        test.update({'matched_episodes':matches_count,'matched_patients':sorted(patient_matches),'matched_seeds':sorted(seed_matches),
                     'changed_paths':len(changed),'counterexamples':[t['trajectory_id'] for a,t in zip(baseline,altered) if a['correct'] and not t['correct']][:50],
                     'intervention':'force first eligible action, then use the same frozen continuation policy; same row and seed',
                     'validation_scope':'offline simulator, not clinical causal evidence'})
        e=deepcopy(candidate); e['validation_results']=test
        e['validation_status']='rejected'
        experiences.append(e)
    adjusted=holm([e['validation_results']['p_accuracy_patient_permutation'] for e in experiences])
    cost_adjusted=holm([e['validation_results']['p_patient_permutation']['decision_cost'] for e in experiences])
    for e,p,pc in zip(experiences,adjusted,cost_adjusted):
        t=e['validation_results']; t['p_accuracy_holm']=p; t['p_cost_holm']=pc
        enough=t['matched_episodes']>=config['minimum_support'] and len(t['matched_patients'])>=3 and len(t['matched_seeds'])>=min(3,len(policies))
        accuracy=t['accuracy']['ci95'][0]; recall=t['abnormal_recall']['ci95'][0]; cost=t['decision_cost']['ci95'][1]
        macro=t['macro_f1']['ci95'][0]
        noninferior=accuracy is not None and recall is not None and macro is not None and accuracy>=-config['accuracy_margin'] and macro>=-config['accuracy_margin'] and recall>=-config['recall_margin']
        benefit=cost is not None and cost<0 and pc<=.05 or accuracy is not None and accuracy>0 and p<=.05
        t['checks']={'minimum_support':enough,'noninferiority':noninferior,'benefit':benefit}
        e['validation_status']='active' if enough and noninferior and benefit else 'rejected'
        e['history']=[{'version':1,'status':'discovered'},{'version':1,'status':'pending_validation'},
                      {'version':1,'status':'validated' if e['validation_status']=='active' else 'rejected'},
                      *([{'version':1,'status':'active'}] if e['validation_status']=='active' else [])]
    save(output/'knowledge.json',experiences)
    save(output/'validation.json',{'wall_seconds':perf_counter()-started,'candidate_count':len(experiences),
                                 'active':sum(e['validation_status']=='active' for e in experiences),
                                 'patient_count':len({r['patient_id'] for r in rows}),'margins':{'accuracy':config['accuracy_margin'],'abnormal_recall':config['recall_margin']},
                                 'selection_note':'All candidates included. No final-evaluation data used.'})
    return experiences
