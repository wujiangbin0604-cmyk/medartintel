import numpy as np
from ..common import ROOT,ARTIFACTS,read,write
from ..data.evidence_cache import EvidenceCache
from ..data.patient_split import indices_for
from ..data.nested_tools import NestedTools
from ..policies.baselines import FixedPolicy,RulePolicy,RandomPolicy
from ..training.train import train
from ..training.evaluation import evaluate
from ..policies.dqn import NeuralPolicy
from research_extensions.rhythm_fusion.src.data import load


def run():
    data=load();lookup={v:i for i,v in enumerate(data['sample_id'])};results=[]
    for protocol in ('nsv','nsvf'):
        for fold in (0,1):
            root=ARTIFACTS/'nested_smoke_v2'/protocol/f'fold{fold}'
            source=EvidenceCache.load(root/'cache')
            lineage=read(root/'cache/lineage.json');timings=[];max_error=0.
            for role in ('policy_train','policy_validation','calibration','outer_evaluation'):
                pool=indices_for(source,role)
                for label in range(len(source.manifest['classes'])):
                    ids=pool[source.arrays['label'][pool]==label]
                    if not len(ids):continue
                    index=int(ids[0]);raw=lookup[source.ids[index]];group=str(source.groups[index]);bundle='final'
                    if role=='policy_train':bundle='inner'+str(next(v['inner_fold'] for v in lineage if v['role']=='policy_train_oof' and group in v['prediction_patients']))
                    tools=NestedTools(root,bundle)
                    for action in range(7):
                        live=tools.execute(data['waveform'][raw],data['rhythm_features'][raw],data['rhythm_valid_mask'][raw],action)
                        error=float(np.nanmax(np.abs(live-source.execute(index,action))));max_error=max(max_error,error)
                        timings.append({'role':role,'class':label,'action':action,**tools.last_timing,'max_error':error})
            if max_error>2e-5:raise ValueError('V2 cached/live mismatch')
            policies=[('CNN',FixedPolicy((0,))),('Fusion',FixedPolicy((3,4))),('Rule',RulePolicy()),('Random',RandomPolicy())]
            for algorithm in ('dqn','double_dqn'):
                folder=root/'runs'/f'{algorithm}_seed42_2000'
                if not (folder/'result.json').exists():
                    train(source,folder,algorithm,2000,42,config={'learning_starts':200,'validation_interval':1000,
                         'env_config':{'sampling':'patient_class'},'validation_sampling':'class_stratified','selection_metric':'class_mean_utility'})
                policies.append((algorithm,NeuralPolicy.load(folder/'best.pt')))
            rows=[]
            for name,policy in policies:
                pool=indices_for(source,'outer_evaluation');pool=np.random.default_rng(42).choice(pool,min(500,len(pool)),replace=False)
                m,_,_=evaluate(policy,source,pool);rows.append({'method':name,'metrics':m})
            results.append({'protocol':protocol,'outer_fold':fold,'status':'Completed','cache_live_max_error':max_error,
                            'metrics':rows,'timings':timings,'F_train':int(np.sum(source.arrays['label'][indices_for(source,'policy_train')]==3))})
            write(ARTIFACTS/'nested_smoke_v2/smoke_results.json',{'status':'Running','results':results})
    write(ARTIFACTS/'nested_smoke_v2/smoke_results.json',{'status':'Completed','results':results})
    print('Nested smoke completed',len(results),flush=True)


if __name__=='__main__':run()
