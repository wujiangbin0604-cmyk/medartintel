import numpy as np
import torch
from torch import nn
from src.rl_agent.policies.dqn import QNetwork, NeuralPolicy, masked_argmax, target_distribution, quantile_loss, action_values
from src.rl_agent.training.replay_buffer import ReplayBuffer
from src.rl_agent.training.evaluation import metrics


def test_shapes_masks_and_quantile_gradients():
    for n in (1,50,100,200):
        z = QNetwork(quantiles=n,dueling=True)(torch.zeros(3,82))
        assert z.shape == (3,9,n)
    q = torch.tensor([[100.,2.,3.]])
    assert masked_argmax(q,torch.tensor([[False,True,True]])).item() == 2
    p = torch.zeros(4,50,requires_grad=True)
    loss = quantile_loss(p,torch.ones(4,50))
    assert torch.isfinite(loss) and loss > 0
    loss.backward()
    assert p.grad.abs().sum() > 0
    assert torch.allclose(action_values(torch.tensor([[[1.,2.,3.,4.]]]),"cvar",.375),torch.tensor([[4/3]]))


def test_double_target_and_terminal_bootstrap():
    class Constant(nn.Module):
        def __init__(self,x): super().__init__(); self.x=torch.tensor(x,dtype=torch.float32)
        def forward(self,s): return self.x[None,:,None].expand(len(s),-1,-1)
    online,target = Constant([0,9,5,99,0,0,0,0,0]),Constant([0,2,7,100,0,0,0,0,0])
    masks = torch.tensor([[False,True,True,False,False,False,False,False,True], [False]*9])
    args = (online,target,torch.zeros(2,82),masks,torch.tensor([1.,-2.]),torch.tensor([False,True]),.5)
    assert torch.allclose(target_distribution(*args, double=True),torch.tensor([[2.],[-2.]]))
    assert torch.allclose(target_distribution(*args, double=False),torch.tensor([[4.5],[-2.]]))


def test_buffer_roundtrip_policy(tmp_path):
    b = ReplayBuffer(3,82)
    for i in range(5): b.add(np.full(82,i,np.float32),0,1,np.zeros(82,np.float32),False,[True]*9)
    assert b.size == 3 and b.sample(8)["obs"].min() >= 2
    m = QNetwork()
    torch.save({"network":{},"state_dict":m.state_dict()},tmp_path/"p.pt")
    p = NeuralPolicy.load(tmp_path/"p.pt")
    assert np.allclose(p.values(np.zeros(82,np.float32))[0],m(torch.zeros(1,82)).mean(-1).detach().numpy()[0])


def test_metrics_recompute_and_all_reject():
    rows=[]
    for i,accepted in enumerate((True,True,False,False)):
        rows.append(dict(label=i,prediction=0,accepted=accepted,probabilities=[1,0,0,0],cost=.02,tool_calls=1,episode_length=2,reward=0.,latency_ms=1.,estimated_tool_latency_ms=2.))
    m = metrics(rows)
    assert m["coverage"] == .5 and m["selective_risk"] == .5
    assert m["correct_acceptance"] == .25 and m["incorrect_acceptance"] == .25
    assert m["macro_f1"] == 1/6
    for r in rows: r["accepted"] = False
    assert metrics(rows)["selective_risk"] is None
