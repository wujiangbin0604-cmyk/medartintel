"""Preserve development runs; reuse only exact per-fold selected configurations."""
import shutil
from datetime import datetime,timezone
from ..common import ROOT,ARTIFACTS,read,write,sha256
from .run_nested_cv import SEEDS,ALGORITHMS,TASKS,config,budget_path,selected_steps,update_status


def main():
    audit=[]
    for protocol in ('nsv','nsvf'):
        for fold in range(5):
            steps=selected_steps(protocol,fold);root=ARTIFACTS/'nested_v2'/protocol/f'fold{fold}'
            for algorithm in ALGORITHMS:
                for seed in SEEDS:
                    folder=root/'runs'/f'{algorithm}_seed{seed}';taskfile=TASKS/'tasks'/f'train_{protocol}_fold{fold}_{algorithm}_seed{seed}.json'
                    item=read(taskfile);saved=read(folder/'protocol.json') if (folder/'protocol.json').exists() else None
                    result=read(folder/'result.json') if (folder/'result.json').exists() else None
                    same=saved and saved['steps']==steps and all(saved['config'].get(k)==v for k,v in config().items())
                    completed=result and result.get('status')=='Completed'
                    record={'protocol':protocol,'fold':fold,'algorithm':algorithm,'seed':seed,'selected_steps':steps}
                    if completed and same:
                        assert sha256(folder/'best.pt')==result['checkpoint_sha256']
                        item['status']='Completed';record['action']='ReuseDeterministicallyEquivalentRun'
                    elif folder.exists() and (not same or not (folder/'resume.pt').exists()):
                        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
                        destination=root/'budget_development'/folder.name/f"steps{saved['steps'] if saved else 'unknown'}_{stamp}"
                        # Verify both absolute paths before moving this owned run directory.
                        assert folder.resolve().is_relative_to(ROOT.resolve()) and destination.resolve().is_relative_to(ROOT.resolve())
                        assert folder.resolve()!=ROOT.resolve() and not destination.exists()
                        destination.parent.mkdir(parents=True,exist_ok=True)
                        shutil.move(str(folder),str(destination));write(destination/'previous_task.json',item)
                        item={'experiment_id':item['experiment_id'],'stage':'train','protocol':protocol,'outer_fold':fold,
                            'algorithm':algorithm,'seed':seed,'status':'Planned','steps':steps}
                        record.update(action='PreserveDevelopmentAndRetrain',archive=str(destination.relative_to(ROOT)))
                    else:
                        item['status']='Planned';record['action']='TrainOrResume'
                    candidate=root/'pilot'/f'dqn_seed42_{steps}'
                    if algorithm=='dqn' and seed==42 and not folder.exists() and (candidate/'result.json').exists():
                        candidate_protocol=read(candidate/'protocol.json');candidate_result=read(candidate/'result.json')
                        assert candidate_protocol['steps']==steps and candidate_result['status']=='Completed'
                        assert candidate_protocol['cache_sha256']==read(root/'cache/manifest.json')['cache_sha256']
                        assert candidate.resolve().is_relative_to(ROOT.resolve()) and folder.resolve().is_relative_to(ROOT.resolve())
                        shutil.copytree(candidate,folder)
                        item.update(status='Completed',steps=steps,result=candidate_result,result_path=str(folder.relative_to(ROOT)),
                            cache_sha256=candidate_protocol['cache_sha256'])
                        record['action']='ReuseOwnFoldSelectedPilot'
                    item['budget_selection_sha256']=sha256(budget_path(protocol,fold));item['budget_protocol']='per-outer-budget-v2.1'
                    write(taskfile,item);audit.append(record)
    write(ARTIFACTS/'patient_splits/budget_reconciliation_v2_1.json',{'status':'Completed','outer_results_viewed':False,'records':audit})
    manifest=read(TASKS/'manifest.json');manifest['budget_protocol']='per-outer-budget-v2.1'
    manifest['budget_selection_scope']='each outer fold own validation patients only';write(TASKS/'manifest.json',manifest);update_status()


if __name__=='__main__':main()
