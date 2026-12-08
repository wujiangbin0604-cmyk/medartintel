"""Atomic, shared request/token/cost/deadline reservations, including every retry."""
import contextlib
import json
import os
import time
from pathlib import Path
from uuid import uuid4
from ..common import write

class BudgetExceeded(RuntimeError):pass

class APIBudgetManager:
    def __init__(self,path,max_requests=40,max_tokens=200000,max_cost=None,deadline=None,initial_requests=0):
        self.path=Path(path);self.max_requests=max_requests;self.max_tokens=max_tokens
        self.max_cost=max_cost;self.deadline=deadline;self.initial_requests=initial_requests

    @contextlib.contextmanager
    def locked(self):
        self.path.parent.mkdir(parents=True,exist_ok=True)
        lock=self.path.with_suffix('.lock')
        end=time.monotonic()+10
        while True:
            try:
                fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY)
                os.write(fd,str(os.getpid()).encode());break
            except (FileExistsError,PermissionError):
                if time.monotonic()>end:raise BudgetExceeded('Budget ledger locked; no request sent')
                time.sleep(.02)
        try:yield
        finally:os.close(fd);lock.unlink()

    def _load(self):
        if self.path.exists():return json.loads(self.path.read_text(encoding='utf-8'))
        return {'authorized_requests':self.max_requests,'requests':self.initial_requests,
            'authorized_tokens':self.max_tokens,'authorized_cost':self.max_cost,'deadline':self.deadline,
            'prompt_tokens':0,'completion_tokens':0,'estimated_cost_usd':0.0,'calls':[]}

    def reserve(self,prompt_upper_bound,output_tokens,metadata=None,cost_upper_bound=None):
        with self.locked():
            state=self._load()
            deadline=state.get('deadline')
            if deadline is not None and time.time()>=deadline:raise BudgetExceeded('Execution deadline exhausted')
            request_limit=min(self.max_requests,state['authorized_requests'])
            if state['requests']>=request_limit:raise BudgetExceeded('Authorized request budget exhausted')
            reserved=sum(c['reserved_tokens'] for c in state['calls'] if c['status']=='Reserved')
            used=state['prompt_tokens']+state['completion_tokens']
            if used+reserved+prompt_upper_bound+output_tokens>min(self.max_tokens,state['authorized_tokens']):
                raise BudgetExceeded('Authorized token budget exhausted')
            cost_limit=state.get('authorized_cost')
            if cost_limit is not None:
                if cost_upper_bound is None:raise BudgetExceeded('Cannot reserve cost without a verified price bound')
                pending=sum(c.get('reserved_cost',0) or 0 for c in state['calls'] if c['status']=='Reserved')
                if state['estimated_cost_usd']+pending+cost_upper_bound>cost_limit:
                    raise BudgetExceeded('Authorized cost budget exhausted')
            rid=uuid4().hex
            state['requests']+=1
            state['calls'].append({'request_id':rid,'status':'Reserved','reserved_tokens':prompt_upper_bound+output_tokens,
                'reserved_cost':cost_upper_bound,'metadata':metadata or {},'time':time.time()})
            write(self.path,state)
            return rid

    def finish(self,rid,usage,status,metadata=None):
        with self.locked():
            state=self._load()
            call=next(c for c in state['calls'] if c['request_id']==rid)
            if call['status']!='Reserved':raise RuntimeError('Request already settled')
            # Failed transport without usage retains token reservation conservatively.
            if usage:
                prompt=int(usage.get('prompt_tokens',0));completion=int(usage.get('completion_tokens',0))
            else:prompt=call['reserved_tokens'];completion=0
            state['prompt_tokens']+=prompt;state['completion_tokens']+=completion
            known_cost=(metadata or {}).get('estimated_cost_usd')
            if known_cost is not None:state['estimated_cost_usd']+=known_cost
            elif call.get('reserved_cost') is not None:state['estimated_cost_usd']+=call['reserved_cost']
            call.update(status=status,usage=usage,metadata={**call['metadata'],**(metadata or {})})
            write(self.path,state)

    def snapshot(self):
        with self.locked():
            s=self._load()
            calls=s.get('calls',[])
            priced=bool(calls) and all(c.get('metadata',{}).get('estimated_cost_usd') is not None for c in calls if c['status']!='Reserved')
            return {**s,'estimated_cost_usd':s.get('estimated_cost_usd') if priced else None,
                'monetary_cost_known':priced,
                'remaining_requests':max(0,min(self.max_requests,s['authorized_requests'])-s['requests'])}

