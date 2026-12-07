"""Small-memory supervisor for the current authorized research run, not a scheduler."""
import json
import subprocess
import time
import uuid
from datetime import datetime,timezone
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
PYTHON=ROOT/'.venv/Scripts/python.exe'
TASKS=ROOT/'experiments/rl_agent'


def read(path):return json.loads(path.read_text(encoding='utf-8-sig'))
def write(path,value):
    path.parent.mkdir(parents=True,exist_ok=True);tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    tmp.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    for attempt in range(100):
        try:tmp.replace(path);return
        except PermissionError:time.sleep(.02)
    raise PermissionError(str(path))


def refresh():
    values=[read(p) for p in sorted((TASKS/'tasks').glob('*.json'))]
    write(TASKS/'status.json',{'updated':datetime.now(timezone.utc).isoformat(),
        'counts':{s:sum(v['status']==s for v in values) for s in ['Planned','Running','Completed','Failed']},'tasks':values})


def run(module,*args):
    name=module.rsplit('.',1)[-1];log=TASKS/'logs'/f'{name}_supervised.log'
    print('Starting',module,*args,flush=True)
    with log.open('a',encoding='utf-8') as out:
        result=subprocess.run([str(PYTHON),'-B','-m',module,*args],cwd=ROOT,stdout=out,stderr=subprocess.STDOUT)
    if result.returncode:raise RuntimeError(f'{module} failed: {result.returncode}, see {log}')
    print('Completed',module,flush=True)


def main():
    started=time.monotonic()
    while True:
        completed=0
        for protocol in ('nsv','nsvf'):
            first_missing=True
            for fold in range(5):
                path=ROOT/'results/rl_agent/nested_v2'/protocol/f'fold{fold}/budget_selection.json'
                item={'experiment_id':f'budget_{protocol}_fold{fold}','protocol':protocol,'outer_fold':fold,
                    'stage':'budget_selection','selection_scope':'this outer fold validation patients only'}
                if path.exists():item.update(status='Completed',result=read(path));completed+=1
                else:
                    item['status']='Running' if first_missing else 'Planned';first_missing=False
                write(TASKS/'tasks'/f"{item['experiment_id']}.json",item)
        refresh()
        if completed==10:break
        if time.monotonic()-started>7200:raise TimeoutError('Check local-budget pilot logs; no training starts without all isolated choices')
        time.sleep(10)
    run('src.rl_agent.experiments.reconcile_budgets')
    run('src.rl_agent.experiments.dispatch_training','--workers','2')
    run('src.rl_agent.experiments.evaluate_nested')
    run('src.rl_agent.experiments.verify_results')
    write(TASKS/'primary_pipeline.json',{'status':'Completed','scope':'per-outer budgets, all main policies, outer evaluation and independent row verification',
        'ended':datetime.now(timezone.utc).isoformat()})


if __name__=='__main__':main()
