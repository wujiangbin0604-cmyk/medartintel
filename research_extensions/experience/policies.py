from __future__ import annotations
from collections import deque
from copy import deepcopy
from time import perf_counter, process_time
from dataclasses import asdict
import hashlib
import os
import numpy as np
import torch
from torch import nn
from .environment import ACTIONS, ECGEnv, Reward, vector
from .common import save


class Policy:
    def __init__(self, name='fixed', seed=0):
        self.name, self.rng, self.seed = name, np.random.default_rng(seed), seed

    def act(self, state, mask):
        valid = np.flatnonzero(mask)
        if self.name == 'random':
            return int(self.rng.choice(valid))
        observed = state['observed_predictions']
        if self.name == 'all':
            for i in range(3):
                if mask[i]:
                    return i
        else:
            for i, a in enumerate(ACTIONS[:3]):
                if a not in observed and mask[i]:
                    if not observed or max(max(p) for p in observed.values()) < (.9 if self.name == 'fixed' else .8):
                        return i
        p = np.mean(list(observed.values()), axis=0) if observed else [1, 0]
        return 5 + int(np.argmax(p))


class DQN(Policy):
    def __init__(self, seed=0, auxiliary=False):
        super().__init__('dqn', seed)
        torch.manual_seed(seed)
        self.auxiliary = auxiliary
        self.network = nn.Sequential(nn.Linear(23 + (8 if auxiliary else 0), 64), nn.ReLU(),
                                     nn.Linear(64, 64), nn.ReLU(), nn.Linear(64, 8))

    def values(self, state, advice=None):
        with torch.inference_mode():
            return self.network(torch.from_numpy(vector(state, (advice or [0.] * 8) if self.auxiliary else None))).numpy()

    def act(self, state, mask):
        return int(np.argmax(np.where(mask, self.values(state, [0.] * 8), -np.inf)))

    def act_with_advice(self, state, mask, advice):
        return int(np.argmax(np.where(mask, self.values(state, advice), -np.inf)))

    def train(self, rows, episodes, path, memory=None, injection='prior', reward=None, stop_after=None):
        target = deepcopy(self.network)
        optimizer = torch.optim.Adam(self.network.parameters(), lr=.001)
        replay = deque(maxlen=20000)
        curve, steps = [], 0
        started, cpu_started = perf_counter(), process_time()
        returns = []
        fingerprint=hashlib.sha256()
        for row in rows:
            fingerprint.update(str(row['beat_id']).encode())
            fingerprint.update(np.asarray(row['probabilities'],dtype=np.float32).tobytes())
            fingerprint.update(np.asarray([row['label'],row['quality'],row['rr']],dtype=np.float32).tobytes())
            fingerprint.update(np.asarray(row['morphology'],dtype=np.float32).tobytes())
        signature={'episodes':episodes,'seed':self.seed,'auxiliary':self.auxiliary,'injection':injection,
                   'reward':asdict(reward or Reward()),'data_sha256':fingerprint.hexdigest(),
                   'raw_memory_sha256':hashlib.sha256(memory.x.tobytes()+'\n'.join(memory.actions).encode()).hexdigest() if hasattr(memory,'x') else None,
                   'memory':[{'id':e['experience_id'],'version':e.get('version',1),'conditions':e['conditions'],'action':e['recommended_action']} for e in getattr(memory,'experiences',[])]}
        resume_path=path.with_suffix('.resume.pt');start_episode=0;prior_wall=prior_cpu=0.
        if resume_path.exists():
            saved=torch.load(resume_path,map_location='cpu',weights_only=True)
            if saved['signature']!=signature:raise ValueError('Training checkpoint protocol/data mismatch')
            self.network.load_state_dict(saved['network']);target.load_state_dict(saved['target']);optimizer.load_state_dict(saved['optimizer'])
            self.rng.bit_generator.state=saved['numpy_rng'];torch.set_rng_state(saved['torch_rng'])
            start_episode=saved['episode'];steps=saved['steps'];curve=saved['curve'];returns=saved['returns']
            prior_wall=saved['wall_seconds'];prior_cpu=saved['cpu_seconds']
            replay.extend(tuple(v.numpy() if k in [0,3,5] else v.item() for k,v in enumerate(sample)) for sample in zip(*saved['replay']))
        def checkpoint(episode):
            buffer=list(zip(*replay))
            tensors=[torch.from_numpy(np.asarray(v)) for v in buffer] if replay else [[] for _ in range(6)]
            payload={'signature':signature,'network':self.network.state_dict(),'target':target.state_dict(),
                     'optimizer':optimizer.state_dict(),'numpy_rng':self.rng.bit_generator.state,'torch_rng':torch.get_rng_state(),
                     'episode':episode,'steps':steps,'curve':curve,'returns':returns,'replay':tensors,
                     'wall_seconds':prior_wall+perf_counter()-started,'cpu_seconds':prior_cpu+process_time()-cpu_started}
            temp=resume_path.with_suffix('.tmp');torch.save(payload,temp);os.replace(temp,resume_path)
        for episode in range(start_episode,episodes):
            env = ECGEnv(rows[int(self.rng.integers(len(rows)))], reward)
            total = 0.
            while not env.done:
                state, mask = env.observe(), env.mask()
                advice = memory.encoding(state, mask) if memory else [0.] * 8
                v = vector(state, advice if self.auxiliary else None)
                epsilon = max(.08, 1 - episode / max(1, episodes * .8))
                if self.rng.random() < epsilon:
                    weights = mask.astype(float)
                    if memory and injection == 'prior':
                        weights += 2 * np.asarray(advice)
                    action = int(self.rng.choice(8, p=weights / weights.sum()))
                else:
                    with torch.no_grad():
                        q = self.network(torch.from_numpy(v)).numpy()
                    action = int(np.argmax(np.where(mask, q, -np.inf)))
                next_state, r, done = env.step(action)
                next_advice = memory.encoding(next_state, env.mask()) if memory else [0.] * 8
                replay.append((v, action, r, vector(next_state, next_advice if self.auxiliary else None), done, env.mask()))
                total += r
                steps += 1
                if len(replay) >= 64:
                    batch = [replay[int(i)] for i in self.rng.choice(len(replay), 64, replace=False)]
                    x, a, rew, nx, terminal, masks = map(np.asarray, zip(*batch))
                    q = self.network(torch.tensor(x)).gather(1, torch.tensor(a)[:, None]).squeeze(1)
                    with torch.no_grad():
                        future = target(torch.tensor(nx)).masked_fill(~torch.tensor(masks), -1e6).max(1).values
                        y = torch.tensor(rew, dtype=torch.float32) + .95 * future * (~torch.tensor(terminal))
                    loss = nn.functional.smooth_l1_loss(q, y)
                    optimizer.zero_grad()
                    loss.backward()
                    nn.utils.clip_grad_norm_(self.network.parameters(), 5.)
                    optimizer.step()
                if steps % 100 == 0:
                    target.load_state_dict(self.network.state_dict())
            returns.append(total)
            if episode == 0 or (episode + 1) % max(1, episodes // 10) == 0:
                curve.append({'episode': episode + 1, 'interactions': steps, 'mean_training_return': float(np.mean(returns[-100:]))})
            if episode + 1 in {max(1, episodes // 5), max(1, episodes // 2)}:
                torch.save(self.network.state_dict(), path.with_name(path.stem + f'_stage{episode+1}.pt'))
            if (episode+1)%max(1,min(100,episodes//10))==0:checkpoint(episode+1)
            if stop_after is not None and episode+1>=stop_after and episode+1<episodes:
                checkpoint(episode+1)
                return {'status':'checkpointed','episodes':episode+1,'interactions':steps}
        torch.save(self.network.state_dict(), path)
        result = {'episodes': episodes, 'interactions': steps, 'wall_seconds': prior_wall+perf_counter() - started,
                  'cpu_seconds':prior_cpu+process_time()-cpu_started,'resumed_from_episode':start_episode,
                  'curve': curve, 'curve_auc': float(np.trapezoid([r['mean_training_return'] for r in curve], [r['interactions'] for r in curve])),
                  'threshold_steps': None, 'threshold_status': 'not measured on held-out patients during fitting'}
        save(path.with_suffix('.json'), result)
        if resume_path.exists():resume_path.unlink()
        return result
