"""Actual retraining for state/tool/sampler ablations; paired post-hoc masks separate."""
import argparse
from ..common import ROOT,ARTIFACTS,read,write
from ..envs.reward import RewardConfig
from ..training.train import train
from ..policies.dqn import NeuralPolicy
from .run_nested_cv import source_for,config,task,selected_steps
from .evaluate_nested import evaluate_method

ABLATIONS={
 'A01_without_RR':{'env':{'disabled':[3,4]}},
 'A02_without_disagreement':{'env':{'hide_features':[71]}},
 'A03_without_quality':{'env':{'disabled':[5]}},
 'A04_without_morphology':{'env':{'disabled':[6]}},
 'A05_without_cost':{'reward':{'cost_lambda':0.}},
 'A06_without_abstention':{'env':{'disabled':[8]}},
 'A07_without_calibration_features':{'env':{'observation_uncalibrated':True}},
 'A08_without_budget_feature':{'env':{'hide_features':[72]}},
 'A09_without_availability_features':{'env':{'hide_features':list(range(31,69))}},
 'A11_single_classifier':{'env':{'disabled':[1,2,3,4,5,6]}},
 'A12_without_balanced_training':{'env':{'sampling':'natural'}}}


def run(protocol,fold,name,seed=42,evaluate=False):
    source=source_for(protocol,fold);spec=ABLATIONS[name];cfg=config();cfg['env_config']={**cfg['env_config'],**spec.get('env',{})}
    reward=RewardConfig(**spec.get('reward',{}));steps=selected_steps(protocol,fold)
    folder=ARTIFACTS/'ablations_v2'/protocol/f'fold{fold}'/f'{name}_seed{seed}'
    def work():
        if (folder/'result.json').exists():return read(folder/'result.json')
        return train(source,folder,'double_dqn',steps,seed,config=cfg,reward=reward,resume=(folder/'resume.pt').exists())
    task(f'ablation_{protocol}_fold{fold}_{name}_seed{seed}',{'stage':'ablation_retrain','protocol':protocol,'outer_fold':fold,'seed':seed,
         'ablation':name,'config':cfg,'reward':vars(reward),'cache_sha256':source.manifest['cache_sha256'],'result_path':str(folder.relative_to(ROOT))},work)
    if evaluate:
        env={k:v for k,v in cfg['env_config'].items() if k not in ('sampling','class_reward_weights')}
        evaluate_method(source,NeuralPolicy.load(folder/'best.pt'),folder/'evaluation',protocol,fold,name,seed,env_config=env)
        # Frozen full-agent intervention, scientifically different from retraining.
        full=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/f'double_dqn_seed{seed}/best.pt'
        if full.is_file() and spec.get('env') and name!='A12_without_balanced_training':evaluate_method(source,NeuralPolicy.load(full),folder/'posthoc_evaluation',protocol,fold,name+'_posthoc',seed,env_config=env)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--protocol',choices=['nsv','nsvf'],default='nsvf');p.add_argument('--folds',nargs='+',type=int,default=list(range(5)));p.add_argument('--seeds',nargs='+',type=int,default=[42]);p.add_argument('--names',nargs='+',default=list(ABLATIONS));p.add_argument('--evaluate',action='store_true');a=p.parse_args()
    for f in a.folds:
        for name in a.names:
            for seed in a.seeds:run(a.protocol,f,name,seed,a.evaluate)
