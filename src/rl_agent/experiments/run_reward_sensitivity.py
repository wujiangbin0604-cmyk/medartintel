"""One-factor development sweeps, with independent training for each reward/sampler."""
import argparse
import shutil
import numpy as np
from ..common import ROOT,ARTIFACTS,read,write,sha256
from ..envs.reward import RewardConfig
from ..data.patient_split import indices_for
from ..training.train import train
from ..policies.dqn import NeuralPolicy
from .batch_evaluation import evaluate_batch
from .run_nested_cv import source_for,config,task,selected_steps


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
    # Fixed 25k development screen within every outer fold; confirmation uses its locked budget.
    reward=RewardConfig(**spec.get('reward',{}));steps=25000
    folder=ARTIFACTS/'reward_sensitivity_v2'/protocol/f'fold{fold}'/f'{name}_seed{seed}'
    def work():
        if (folder/'result.json').exists():return read(folder/'result.json')
        base=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/f'double_dqn_seed{seed}'
        if steps==selected_steps(protocol,fold) and cfg==config() and reward==RewardConfig():
            folder.mkdir(parents=True,exist_ok=True)
            for name in ('best.pt','protocol.json','history.json','result.json'):shutil.copy2(base/name,folder/name)
            write(folder/'reused_main.json',{'source':str(base.relative_to(ROOT)),'sha256':sha256(base/'best.pt'),'reason':'identical complete configuration'})
            return read(folder/'result.json')
        return train(source,folder,'double_dqn',steps,seed,config=cfg,reward=reward,resume=(folder/'resume.pt').exists())
    result=task(f'sensitivity_{protocol}_fold{fold}_{name}_seed{seed}',{'stage':'development_sensitivity','protocol':protocol,'outer_fold':fold,
           'seed':seed,'config':cfg,'reward':vars(reward),'steps':steps,'result_path':str(folder.relative_to(ROOT)),
           'selection_scope':'this fold validation only, no outer evaluation'},work)
    if not (folder/'development_metrics.json').exists():
        validation=indices_for(source,'policy_validation');policy=NeuralPolicy.load(folder/'best.pt')
        env={k:v for k,v in cfg['env_config'].items() if k not in ('sampling','class_reward_weights')}
        native,_=evaluate_batch(policy,source,validation,reward=reward,env_config=env)
        reference,rows=evaluate_batch(policy,source,validation,reward=RewardConfig())
        score=float(np.mean([np.mean([r['reward'] for r in rows if r['label']==k]) for k in range(len(source.manifest['classes']))]))
        write(folder/'development_metrics.json',{'status':'Completed','protocol':protocol,'fold':fold,'name':name,'config':cfg,'reward':vars(reward),
            'native_training_objective':native,'common_reference':reference,'class_mean_reference_utility':score,
            'scope':'own validation patients only; reference uses common 1/-2/-.3 reward, lambda1 and manual tool costs for comparability'})
    return result


def select_reward(protocol,fold):
    root=ARTIFACTS/'reward_sensitivity_v2'/protocol/f'fold{fold}';candidates=[]
    for name in variants():
        path=root/f'{name}_seed42/development_metrics.json'
        if not path.exists():raise RuntimeError('Complete all prespecified local development configurations first')
        if name.startswith(('alpha_','beta_','lambda_')):candidates.append(read(path))
    best=max(candidates,key=lambda r:(r['class_mean_reference_utility'],r['reward']==vars(RewardConfig()),-r['common_reference']['average_cost']))
    write(root/'selected_reward.json',{'status':'Completed','selected_name':best['name'],'reward':best['reward'],
        'score':best['class_mean_reference_utility'],'selection_scope':'own validation patients; maximum common class-mean utility; ties prefer default then lower cost',
        'candidate_names':[r['name'] for r in candidates]})
    return best


def confirm(protocol,fold,seed):
    best=select_reward(protocol,fold);source=source_for(protocol,fold);cfg=config();reward=RewardConfig(**best['reward']);steps=selected_steps(protocol,fold)
    root=ARTIFACTS/'reward_sensitivity_v2'/protocol/f'fold{fold}';folder=root/'confirmation'/f'seed{seed}'
    def work():
        if (folder/'result.json').exists():return read(folder/'result.json')
        equivalent=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs'/f'double_dqn_seed{seed}' if reward==RewardConfig() else root/f"{best['name']}_seed42" if seed==42 and steps==25000 else None
        if equivalent:
            folder.mkdir(parents=True,exist_ok=True)
            for name in ('best.pt','protocol.json','history.json','result.json'):shutil.copy2(equivalent/name,folder/name)
            write(folder/'reused.json',{'path':str(equivalent.relative_to(ROOT)),'reason':'same configuration and total training budget'})
            return read(folder/'result.json')
        return train(source,folder,'double_dqn',steps,seed,config=cfg,reward=reward,resume=(folder/'resume.pt').exists())
    return task(f'reward_confirm_{protocol}_fold{fold}_seed{seed}',{'stage':'reward_confirmation','protocol':protocol,'outer_fold':fold,'seed':seed,
        'reward':vars(reward),'selected_name':best['name'],'result_path':str(folder.relative_to(ROOT)),'steps':steps},work)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--protocol',default='nsvf',choices=['nsv','nsvf']);p.add_argument('--names',nargs='+');a=p.parse_args()
    specs=variants()
    for name in a.names or list(specs):run(a.protocol,name,specs[name])
