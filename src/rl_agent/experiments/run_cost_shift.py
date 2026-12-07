"""Cost-visible/blind random-cost fitting and independent target cost adaptation."""
import argparse
import numpy as np
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..training.train import train
from ..data.patient_split import indices_for
from ..envs.action_registry import COSTS
from ..policies.dqn import NeuralPolicy
from .run_nested_cv import source_for,config,selected_steps,task
from .run_external_transfer import build_cache,sample_labels
from .batch_evaluation import evaluate_batch
from .evaluate_nested import save_predictions

SEEDS=[42,123,2026]
GROUPS=['random_cost_visible','random_cost_blind','target_finetuned','target_scratch']


def folder_for(protocol,group,seed):return ARTIFACTS/'cost_shift_v2'/protocol/'policies'/f'{group}_seed{seed}'


def run(protocol,group,seed):
    target=group.startswith('target_');source=build_cache(protocol,'frozen') if target else source_for(protocol,0)
    cfg=config();cfg['env_config']={**cfg['env_config'],'cost_randomization':[.5,2.]}
    if group=='random_cost_blind':cfg['env_config']['hide_features']=list(range(75,82))
    if target:
        fit=sample_labels({'label':source.arrays['label']},indices_for(source,'policy_train'),50)
        cfg['training_ids']=fit.tolist()
        if group=='target_finetuned':
            checkpoint=folder_for(protocol,'random_cost_visible',seed)/'best.pt'
            cfg.update(initial_checkpoint=str(checkpoint.relative_to(ROOT).as_posix()),initial_checkpoint_sha256=sha256(checkpoint))
    folder=folder_for(protocol,group,seed);steps=10000 if target else selected_steps(protocol,0)
    def work():
        return read(folder/'result.json') if (folder/'result.json').exists() else train(source,folder,'dqn',steps,seed,config=cfg,resume=(folder/'resume.pt').exists())
    return task(f'cost_{protocol}_{group}_seed{seed}',{'stage':'cost_generalization_training','protocol':protocol,'seed':seed,
        'dataset':'INCART' if target else 'MIT-BIH','group':group,'config':cfg,'result_path':str(folder.relative_to(ROOT)),
        'cache_sha256':source.manifest['cache_sha256'],'source_protocol':'fixed predeclared U(0.5,2) independent tool-cost multiplier per training episode'},work)


def evaluate(protocol):
    source=build_cache(protocol,'frozen');ids=indices_for(source,'outer_evaluation');rows=[]
    for group in GROUPS:
        for seed in SEEDS:
            p=folder_for(protocol,group,seed)/'result.json'
            if not p.exists() or read(p)['status']!='Completed':raise RuntimeError('Freeze every cost-study policy before target evaluation')
    for tool,name in ((0,'CNN'),(4,'Fusion'),(3,'RR')):
        for multiplier in (.5,1.,2.):
            costs=list(COSTS);costs[tool]*=multiplier
            for group in ['fixed_training_cost_visible']+GROUPS:
                for seed in SEEDS:
                    checkpoint=ARTIFACTS/'nested_v2'/protocol/'fold0/runs'/f'dqn_seed{seed}/best.pt' if group=='fixed_training_cost_visible' else folder_for(protocol,group,seed)/'best.pt'
                    env={'costs':costs}
                    if group=='random_cost_blind':env['hide_features']=list(range(75,82))
                    policy=NeuralPolicy.load(checkpoint);m,predictions=evaluate_batch(policy,source,ids,env_config=env)
                    row={'protocol':protocol,'tool':name,'multiplier':multiplier,'group':group,'seed':seed,
                        'samples':len(ids),'patients':len(set(source.groups[ids])),'coverage':m['coverage'],'risk':m['selective_risk'],
                        'macro_f1':m['macro_f1'],'mean_reward':m['average_reward'],'average_cost':m['average_cost'],
                        'average_tool_calls':m['average_tool_calls'],'checkpoint_sha256':sha256(checkpoint),'patients_metrics':m['patients']}
                    rows.append(row)
                    output=ARTIFACTS/'cost_shift_v2'/protocol/'evaluation'/f'{name}_{multiplier}_{group}_seed{seed}.json'
                    save_predictions(output,{'metrics':row,'predictions':predictions})
    write(ARTIFACTS/'cost_shift_v2'/protocol/'summary.json',{'status':'Completed','rows':rows,
        'scope':'all untouched INCART outer patients; same frozen base classifiers across cost-policy arms; separate target policy adaptation patients',
        'target_label_cap_per_class':50,'target_interaction_steps':10000,'source_training_multiplier':[.5,2.],
        'limitation':'Blind policy still observes remaining budget and legal-action mask; no claim of total cost-information removal.'})


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--protocol',choices=['nsv','nsvf'],default='nsvf');p.add_argument('--stage',choices=['train','evaluate'],default='train');p.add_argument('--groups',nargs='+',default=GROUPS);p.add_argument('--seeds',type=int,nargs='+',default=SEEDS);a=p.parse_args()
    if a.stage=='train':
        for group in a.groups:
            for seed in a.seeds:run(a.protocol,group,seed)
    else:evaluate(a.protocol)
