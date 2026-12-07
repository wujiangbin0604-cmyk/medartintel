import numpy as np
import torch
import pytest
from src.rl_agent.data.evidence_cache import EvidenceCache
from src.rl_agent.training.train import train


@pytest.mark.parametrize('random_costs',[False,True])
def test_resume_restores_replay_rng_and_episode(tmp_path,random_costs):
    arrays={"patient_group":np.array(['fit','val']),"heartbeat_id":np.array(['a','b']),"label":np.array([0,0])}
    for a in range(7):
        arrays[f'tool_{a}']=np.tile([.97,.01,.01,.01],(2,1)).astype(np.float32) if a in (0,1,2,4) else np.ones((2,7 if a==3 else 4),np.float32)
    source=EvidenceCache(arrays,{"cache_sha256":"fixture","protocol":{"partitions":{"policy_train":["fit"],"policy_validation":["val"]}}})
    cfg=dict(buffer_size=100,batch_size=8,learning_starts=8,target_update_interval=10)
    if random_costs:cfg['env_config']={'cost_randomization':[.5,2.]}
    full=tmp_path/'full';split=tmp_path/'split'
    train(source,full,steps=40,config=cfg)
    counter=[0]
    def control():
        counter[0]+=1
        return 'Paused' if counter[0]==18 else 'Running'
    result=train(source,split,steps=40,config=cfg,control=control)
    assert result['status']=='Paused' and result['step']==17
    train(source,split,steps=40,config=cfg,resume=True)
    a=torch.load(full/'last.pt',weights_only=True)
    b=torch.load(split/'last.pt',weights_only=True)
    assert all(torch.equal(a['state_dict'][k],b['state_dict'][k]) for k in a['state_dict'])
