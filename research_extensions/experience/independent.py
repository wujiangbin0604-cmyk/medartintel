"""Optional Full-profile independent seed/stage discovery; never fabricate missing cells."""
from pathlib import Path
import numpy as np
from .common import save
from .discovery import discover
from .environment import ACTIONS, matches


def functional_agreement(left,right,states):
    def recommendation(items,state):
        used=state.get('actions',[])
        terminal=any(a in used for a in ACTIONS[5:])
        actions={e['recommended_action'] for e in items if not terminal and matches(state,e['conditions'])
                 and (e['recommended_action'] in ACTIONS[5:] or e['recommended_action'] not in used and state['step']<5)}
        return next(iter(actions)) if len(actions)==1 else None
    paired=[(recommendation(left,s),recommendation(right,s)) for s in states]
    union=[(a,b) for a,b in paired if a is not None or b is not None]
    overlap=[(a,b) for a,b in paired if a is not None and b is not None]
    return {'state_count':len(states),'left_covered':sum(a is not None for a,b in paired),'right_covered':sum(b is not None for a,b in paired),
            'coverage_union':len(union)/len(states) if states else 0.,
            'both_covered':len(overlap),'functional_agreement_on_union':sum(a==b for a,b in union)/len(union) if union else None,
            'action_agreement_on_overlap':sum(a==b for a,b in overlap)/len(overlap) if overlap else None}


def discovery_grid(traces,output,cfg):
    output=Path(output);items={};rng=np.random.default_rng(cfg['split_seed'])
    for seed in cfg['seeds']:
        for stage in ['random','early','middle','late']:
            data=[t for t in traces if t['seed']==seed and t['training_stage']==stage]
            if not data:continue
            size=min(cfg['llm_trajectory_budget'],len(data))
            sample=[data[int(i)] for i in rng.choice(len(data),size,replace=False)]
            label=f'seed{seed}-{stage}'
            items[label]=discover(sample,output/label,label,cfg['llm_rounds'])
    states=[s['state'] for t in traces for s in t['state_transitions']]
    comparisons=[]
    for i,(a,left) in enumerate(items.items()):
        for b,right in list(items.items())[i+1:]:
            comparisons.append({'left':a,'right':b,**functional_agreement(left,right,states)})
    save(output/'functional_reproducibility.json',comparisons)
    return items
