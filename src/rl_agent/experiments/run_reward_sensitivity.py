"""One-factor development sweeps, with independent training for each reward/sampler."""
import argparse
import numpy as np
from ..common import ARTIFACTS,read,write
from ..envs.reward import RewardConfig
from ..data.patient_split import indices_for
from ..training.train import train
from .run_nested_cv import source_for,config,task


def variants():
    specs={}
    for a in (1.,2.,3.,5.):specs[f'alpha_{a}']={'reward':{'incorrect':a}}
    for b in (.1,.3,.5,.8):specs[f'beta_{b}']={'reward':{'abstention':b}}
    for lam in (0.,.25,.5,1.,2.):specs[f'lambda_{lam}']={'reward':{'cost_lambda':lam}}
    for mode in ('natural','class','patient','patient_class'):specs['sampling_'+mode]={'env':{'sampling':mode}}
    specs['class_balanced_reward']={'class_reward':True,'env':{'sampling':'natural'}}
    for name in ('uniform','measured','hybrid'):specs['cost_'+name]={'cost_model':name}
    return specs


def run(protocol,name,spec,fold=0,seed=42):
    source=source_for(protocol,fold);cfg=config();cfg['env_config']={**cfg['env_config'],**spec.get('env',{})}
    if spec.get('class_reward'):
        y=source.arrays['label'][indices_for(source,'policy_train')];counts=np.bincount(y,minlength=len(source.manifest['classes']))
        weights=1/np.maximum(counts,1);weights/=weights.mean();cfg['env_config']['class_reward_weights']=weights.tolist()
    if spec.get('cost_model'):
        default=np.array([.08,.04,.02,.03,.12,.03,.05]);measured=source.manifest.get('tool_latency')
        if spec['cost_model']=='uniform':costs=np.ones(7)*default.sum()/7
        else:
            if not measured:raise RuntimeError('Measure real tool latency before timed-cost training')
            costs=np.array([measured[str(a)]['p50_ms'] for a in range(7)]);costs=costs/costs.sum()*default.sum()
            if spec['cost_model']=='hybrid':costs=(costs+default)/2
        cfg['env_config']['costs']=costs.tolist()+[0.,0.]
    reward=RewardConfig(**spec.get('reward',{}));steps=read(ARTIFACTS/'nested_v2'/protocol/'budget_selection.json')['selected_steps']
    folder=ARTIFACTS/'reward_sensitivity_v2'/protocol/f'fold{fold}'/f'{name}_seed{seed}'
    def work():
        if (folder/'result.json').exists():return read(folder/'result.json')
        return train(source,folder,'double_dqn',steps,seed,config=cfg,reward=reward,resume=(folder/'resume.pt').exists())
    return task(f'sensitivity_{protocol}_fold{fold}_{name}_seed{seed}',{'stage':'development_sensitivity','protocol':protocol,'outer_fold':fold,
           'seed':seed,'config':cfg,'reward':vars(reward),'selection_scope':'validation only, no outer evaluation'},work)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--protocol',default='nsvf',choices=['nsv','nsvf']);p.add_argument('--names',nargs='+');a=p.parse_args()
    specs=variants()
    for name in a.names or list(specs):run(a.protocol,name,specs[name])
