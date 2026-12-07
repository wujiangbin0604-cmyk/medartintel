"""One recoverable registered study per subprocess, avoiding a torch-heavy parent."""
import argparse
from ..common import ROOT,ARTIFACTS,read,write
from .run_nested_cv import task,source_for,SEEDS


def evaluate_ablation(protocol):
    from .run_ablation import run,ABLATIONS
    from .evaluate_nested import evaluate_method
    from ..policies.dqn import NeuralPolicy
    from ..policies.baselines import FixedPolicy
    for fold in range(5):
        source=source_for(protocol,fold);root=ARTIFACTS/'ablations_v2'/protocol/f'fold{fold}'
        for name in ABLATIONS:run(protocol,fold,name,evaluate=True)
        checkpoint=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}/runs/double_dqn_seed42/best.pt'
        evaluate_method(source,NeuralPolicy.load(checkpoint),root/'A00_full/evaluation',protocol,fold,'A00_full',42)
        evaluate_method(source,FixedPolicy((0,1,2,3,4,5,6)),root/'A10_fixed_order/evaluation',protocol,fold,'A10_fixed_order',42)
    return {'status':'Completed'}


def evaluate_rewards(protocol):
    from .run_reward_sensitivity import variants,select_reward
    from .evaluate_nested import evaluate_method
    from ..policies.dqn import NeuralPolicy
    for fold in range(5):
        root=ARTIFACTS/'reward_sensitivity_v2'/protocol/f'fold{fold}';source=source_for(protocol,fold)
        select_reward(protocol,fold)
        for name in variants():
            folder=root/f'{name}_seed42';policy=NeuralPolicy.load(folder/'best.pt')
            evaluate_method(source,policy,folder/'evaluation',protocol,fold,'Sensitivity_'+name,42)
            if name.startswith('cost_'):
                config=read(folder/'development_metrics.json')['config'];env=config['env_config'].copy();env.pop('sampling',None)
                evaluate_method(source,policy,folder/'native_cost_evaluation',protocol,fold,'NativeCost_'+name,42,env_config=env)
        for seed in SEEDS:
            folder=root/'confirmation'/f'seed{seed}'
            evaluate_method(source,NeuralPolicy.load(folder/'best.pt'),folder/'evaluation',protocol,fold,'M05_SelectedReward',seed)
    return {'status':'Completed'}


def execute(job):
    p=job['protocol'];kind=job['kind'];fold=job.get('outer_fold',0);seed=job.get('seed',42)
    if kind=='ablation':
        from .run_ablation import run
        return run(p,fold,job['variant'],seed)
    if kind=='sensitivity':
        from .run_reward_sensitivity import run,variants
        return run(p,job['variant'],variants()[job['variant']],fold,seed)
    if kind=='reward_confirmation':
        from .run_reward_sensitivity import confirm
        return confirm(p,fold,seed)
    if kind=='risk':
        from .run_risk_sensitive import run
        return run(p,fold,seed,job['quantiles'],job['risk'],job['tau'])
    if kind=='external':
        from .run_external_transfer import train_target
        return train_target(p,job['group'],job['label_cap'],job['steps'])
    if kind=='cost':
        from .run_cost_shift import run
        return run(p,job['group'],seed)
    def work():
        if kind=='evaluate_ablation':return evaluate_ablation(p)
        if kind=='evaluate_rewards':return evaluate_rewards(p)
        if kind=='evaluate_risk':
            from .run_risk_sensitive import evaluate
            evaluate(p)
        elif kind=='evaluate_external':
            from .run_external_transfer import evaluate
            evaluate(p)
        elif kind=='evaluate_cost':
            from .run_cost_shift import evaluate
            evaluate(p)
        elif kind=='robustness':
            from .run_robustness import run
            run(p)
        elif kind=='knowledge':
            from .analyze_policy_v2 import require_final_main,representation,consistency,conditional_transitions,interventions
            import torch
            from threadpoolctl import threadpool_limits
            require_final_main();torch.set_num_threads(2)
            with threadpool_limits(limits=2):
                for f in range(5):representation(p,f);consistency(p,f);conditional_transitions(p,f)
                for f in range(5):interventions(p,f)
        elif kind=='llm':
            from .evaluate_llm_agent import main
            main()
            result=read(ARTIFACTS/'llm/evaluation.json')
            if result.get('status')!='Completed':raise RuntimeError(f"LLM task suite status: {result.get('status')}; see results/rl_agent/llm/evaluation.json")
            return {'status':result['status'],'tasks':len(result.get('rows',[])),'provider_requests':result.get('request_budget')}
        else:raise ValueError('Unregistered study kind')
        return {'status':'Completed'}
    return task(job['experiment_id'],{**job,'stage':kind},work)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('identifier');args=parser.parse_args()
    manifest=read(ROOT/'experiments/rl_agent/extended_manifest.json')
    job=next((j for j in manifest['jobs'] if j['experiment_id']==args.identifier),None)
    if job is None:raise ValueError('Study is not registered')
    execute(job)
