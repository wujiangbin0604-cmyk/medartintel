"""Bounded process workers, waiting for locked development-only budget choices."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
import os,time
from ..common import ARTIFACTS,read,write
from .run_nested_cv import run_train,SEEDS,ALGORITHMS,update_status


def main():
    p=argparse.ArgumentParser();p.add_argument('--workers',type=int,default=4);a=p.parse_args()
    selected={};started=time.monotonic()
    while len(selected)<2:
        for protocol in ('nsv','nsvf'):
            path=ARTIFACTS/'nested_v2'/protocol/'budget_selection.json'
            if path.is_file():selected[protocol]=read(path)['selected_steps']
        if len(selected)<2:
            if time.monotonic()-started>7200:raise TimeoutError('Development budget choices not completed')
            time.sleep(5)
    jobs=[]
    for algorithm in ALGORITHMS:
        for protocol in ('nsv','nsvf'):
            for fold in range(5):
                for seed in SEEDS:jobs.append((protocol,fold,algorithm,seed,selected[protocol]))
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        pending={pool.submit(run_train,*job):job for job in jobs}
        for future in as_completed(pending):
            job=pending[future]
            try:future.result();print('Completed',job,flush=True)
            except Exception as exc:print('Failed',job,type(exc).__name__,str(exc),flush=True)
    update_status()


if __name__=='__main__':main()
