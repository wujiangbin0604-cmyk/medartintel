from __future__ import annotations
from copy import deepcopy
from typing import Literal
from pydantic import BaseModel, Field, model_validator
import numpy as np
from .environment import ACTIONS, matches
from .common import save, read

FIELDS = ['quality','step','cost','rr','disagreement'] + [f'{m}.{v}' for m in ACTIONS[:3] for v in ['confidence','prediction']]
TYPES = ['model_selection','tool_order','early_stopping','error_avoidance','signal_quality','model_conflict','uncertainty','cost_optimization','failure_boundary']


class Condition(BaseModel):
    field: str
    op: Literal['ge','le','eq','gt','lt']
    value: float = Field(allow_inf_nan=False)

    @model_validator(mode='after')
    def permitted(self):
        if self.field not in FIELDS:
            raise ValueError('Only observable, allowlisted state fields may be used')
        return self


class Candidate(BaseModel):
    experience_type: Literal['model_selection','tool_order','early_stopping','error_avoidance','signal_quality','model_conflict','uncertainty','cost_optimization','failure_boundary']
    description: str = Field(min_length=8, max_length=2000)
    conditions: list[Condition] = Field(min_length=1, max_length=8)
    recommended_action: Literal['lr','rf','cnn','morphology','rr','predict_N','predict_V','abstain']
    alternative_actions: list[str] = Field(default_factory=list)
    failure_conditions: list[str] = Field(default_factory=list)

    @model_validator(mode='after')
    def permitted(self):
        if self.experience_type not in TYPES or self.recommended_action not in ACTIONS:
            raise ValueError('Unknown experience type/action')
        if any(a not in ACTIONS for a in self.alternative_actions):
            raise ValueError('Unknown alternative action')
        return self


class Memory:
    def __init__(self, experiences=(), allow_unvalidated=False, disabled=()):
        self.experiences = [deepcopy(e) for e in experiences if e['experience_id'] not in disabled and
                            (e.get('validation_status') == 'active' or allow_unvalidated and e.get('validation_status') != 'deprecated')]
        self.uses = {}

    def recommend(self, state, mask):
        eligible = [e for e in self.experiences if mask[ACTIONS.index(e['recommended_action'])] and matches(state,e['conditions'])]
        actions = {e['recommended_action'] for e in eligible}
        # Conflicts are an abstention from advice, never a label-dependent tie-break.
        if len(actions) != 1:
            return None
        e = sorted(eligible,key=lambda x:x['experience_id'])[0]
        self.uses[e['experience_id']] = self.uses.get(e['experience_id'],0)+1
        return e

    def encoding(self, state, mask):
        e=self.recommend(state,mask); v=[0.]*8
        if e:
            v[ACTIONS.index(e['recommended_action'])]=1.
        return v

    def conflicts(self):
        return [(a['experience_id'],b['experience_id']) for i,a in enumerate(self.experiences) for b in self.experiences[i+1:]
                if a['conditions']==b['conditions'] and a['recommended_action']!=b['recommended_action']]


def revise(experiences, identifier, status, reason):
    if status not in ['active','deprecated','pending_validation']:
        raise ValueError('Invalid lifecycle state')
    items=deepcopy(experiences)
    for e in items:
        if e['experience_id']==identifier:
            if status=='active' and e['validation_status'] not in ['validated','active']:
                raise ValueError('Independent validation is required before activation')
            e.setdefault('history',[]).append({'version':e['version'],'status':e['validation_status'],'reason':reason})
            e['version']+=1; e['validation_status']=status
            return items
    raise KeyError(identifier)
