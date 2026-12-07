"""Predeclared development quantile sweep and independently trained CVaR study."""
import argparse
import numpy as np
from ..common import ARTIFACTS,ROOT,read,write,sha256
from ..training.train import train
from ..policies.dqn import NeuralPolicy
from .run_nested_cv import source_for,config,task,SEEDS
from .evaluate_nested import evaluate_method


def run(protocol,fold,seed,quantiles=50,risk='cvar',tau=.2):
    cfg={**config(),'quantiles':quantiles,'risk':risk,'tau':tau}
    source=source_for(protocol,fold);steps=read(ARTIFACTS/'nested_v2'/protocol/'budget_selection.json')['selected_steps']
    name=f'q{quantiles}_{risk}_tau{tau}_seed{seed}'
    folder=ARTIFACTS/'risk_sensitive_v2'/protocol/f'fold{fold}'/name
    def work():
        result=read(folder/'result.json') if (folder/'result.json').exists() else train(source,folder,'qr_dqn',steps,seed,config=cfg,resume=(folder/'resume.pt').exists())
        return {**result,'path':str(folder.relative_to(ROOT))}
    task(f'risk_{protocol}_fold{fold}_{name}',{'stage':'risk_sensitive_training','protocol':protocol,'outer_fold':fold,
        'algorithm':'qr_dqn','seed':seed,'config':cfg,'cache_sha256':source.manifest['cache_sha256'],
        'source_sha256':sha256(ROOT/'src/rl_agent/training/train.py'),'result_path':str(folder.relative_to(ROOT)),
        'risk_scope':'risk changes behavior and bootstrap action selection; quantile regression still fits complete Bellman distribution'},work)
    return folder


def evaluate(protocol):
    from .run_nested_cv import ALGORITHMS
    for fold in range(5):
        for algorithm in ALGORITHMS:
            for seed in SEEDS:
                p=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/f'{algorithm}_seed{seed}/result.json'
                if not p.exists() or read(p)['status']!='Completed':raise RuntimeError('Freeze main runs before risk outer evaluation')
    summary=[]
    for fold in range(5):
        source=source_for(protocol,fold)
        for seed in SEEDS:
            checkpoint=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/f'qr_dqn_seed{seed}/best.pt'
            for risk in ('mean','quantile','cvar'):
                for tau in ((1.,) if risk=='mean' else (.1,.2,.5,1.)):
                    policy=NeuralPolicy.load(checkpoint);policy.risk=risk;policy.tau=tau
                    folder=ARTIFACTS/'risk_sensitive_v2'/protocol/f'fold{fold}'/f'inference_{risk}_tau{tau}_seed{seed}'
                    m=evaluate_method(source,policy,folder/'evaluation',protocol,fold,f'Inference_{risk}_{tau}',seed)
                    rows=read(folder/'evaluation/predictions.json');returns=np.array([r['reward'] for r in rows])
                    summary.append({'protocol':protocol,'fold':fold,'seed':seed,'risk':risk,'tau':tau,'scope':'inference_only',
                        'lower_tail_return_10pct':float(np.sort(returns)[:max(1,int(np.ceil(.1*len(returns))))].mean()),
                        'mean_reward':m['mean_reward'],'coverage':m['coverage'],'risk_error':m['selective_risk']})
            trained=ARTIFACTS/'risk_sensitive_v2'/protocol/f'fold{fold}'/f'q50_cvar_tau0.2_seed{seed}'
            if (trained/'result.json').exists():
                m=evaluate_method(source,NeuralPolicy.load(trained/'best.pt'),trained/'evaluation',protocol,fold,'Trained_CVaR_0.2',seed)
                summary.append({'protocol':protocol,'fold':fold,'seed':seed,'risk':'cvar','tau':.2,'scope':'training_and_inference',
                    'mean_reward':m['mean_reward'],'coverage':m['coverage'],'risk_error':m['selective_risk']})
    write(ARTIFACTS/'risk_sensitive_v2'/protocol/'summary.json',{'status':'Completed','rows':summary})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--protocol',choices=['nsv','nsvf'],default='nsvf');p.add_argument('--stage',choices=['development','confirm','evaluate'],default='development');a=p.parse_args()
    if a.stage=='development':
        for quantiles in (50,100,200):run(a.protocol,0,42,quantiles,'mean',1.)
        for risk in ('quantile','cvar'):
            for tau in (.1,.2,.5,1.):run(a.protocol,0,42,50,risk,tau)
    elif a.stage=='confirm':
        for fold in range(5):
            for seed in SEEDS:run(a.protocol,fold,seed)
    else:evaluate(a.protocol)
