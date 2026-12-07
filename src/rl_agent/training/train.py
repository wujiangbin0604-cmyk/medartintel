"""Masked DQN family with validation selection, resumable replay and RNG state."""
import argparse
import copy
import json
import random
import time
from pathlib import Path
import numpy as np
import torch
from ..common import ROOT,ARTIFACTS, write, sha256
from ..data.evidence_cache import EvidenceCache
from ..data.patient_split import indices_for
from ..envs.ecg_analysis_env import CachedECGAnalysisEnv
from ..envs.observation_builder import OBSERVATION_DIM
from ..envs.reward import RewardConfig
from ..policies.dqn import QNetwork, NeuralPolicy, masked_argmax, action_values, target_distribution, quantile_loss
from .replay_buffer import ReplayBuffer
from .evaluation import evaluate

DEFAULTS = dict(learning_rate=.0003, gamma=.99, batch_size=128, buffer_size=100000,
                learning_starts=2000, target_update_interval=1000, train_freq=4,
                exploration_fraction=.30, final_eps=.05, quantiles=50, budget=.5, risk="mean", tau=.2)


def train(source, output, algorithm="double_dqn", steps=25000, seed=42, config=None,
          reward=None, callback=None, control=None, resume=False):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    cfg = {**DEFAULTS, **(config or {})}
    if algorithm not in ("dqn", "double_dqn", "dueling_double_dqn", "qr_dqn"):
        raise ValueError("Unsupported algorithm")
    if steps < 1 or cfg["batch_size"] < 1 or cfg["buffer_size"] < cfg["batch_size"]:
        raise ValueError("Invalid training sizes")
    torch.set_num_threads(2)
    torch.manual_seed(seed)
    np.random.seed(seed)
    random.seed(seed)
    rng = np.random.default_rng(seed)
    reward = reward or RewardConfig()
    train_ids=indices_for(source,"policy_train")
    if cfg.get('training_ids') is not None:
        requested=np.asarray(cfg['training_ids'],dtype=int)
        if not set(requested).issubset(set(train_ids)):raise ValueError('Few-shot IDs exceed policy fitting partition')
        train_ids=requested
    env = CachedECGAnalysisEnv(source, train_ids, budget=cfg["budget"],
                               reward=reward, patient_balanced=True,**cfg.get('env_config',{}))
    network = dict(quantiles=cfg["quantiles"] if algorithm == "qr_dqn" else 1,
                   dueling=algorithm == "dueling_double_dqn")
    online = QNetwork(**network)
    if cfg.get('initial_checkpoint'):
        initial_path=Path(cfg['initial_checkpoint'])
        if not initial_path.is_absolute():initial_path=ROOT/initial_path
        initial=torch.load(initial_path,map_location='cpu',weights_only=True)
        if initial['network']!=network:raise ValueError('Policy transfer architecture mismatch')
        if sha256(initial_path)!=cfg['initial_checkpoint_sha256']:raise ValueError('Initial policy hash changed')
        online.load_state_dict(initial['state_dict'])
    target = copy.deepcopy(online).eval()
    optimizer = torch.optim.Adam(online.parameters(), lr=cfg["learning_rate"])
    replay = ReplayBuffer(cfg["buffer_size"], OBSERVATION_DIM, seed)
    obs, info = env.reset(seed=seed)
    start_step, best_score, history, episode_returns, episode_return = 0, -float("inf"), [], [], 0.
    provenance = {"algorithm": algorithm, "seed": seed, "steps": steps, "config": cfg,
                  "reward": vars(reward), "cache_sha256": source.manifest["cache_sha256"],
                  "protocol": source.manifest["protocol"], "selection": cfg.get('selection_metric',"maximum mean validation utility; tie keeps earlier checkpoint")}
    if (output / "protocol.json").exists():
        from ..common import read
        if read(output / "protocol.json") != provenance:
            raise ValueError("Run provenance changed; choose new output")
        if not resume:
            raise FileExistsError("Run exists; request explicit resume or new output")
    write(output / "protocol.json", provenance)
    if resume:
        b = torch.load(output / "resume.pt", map_location="cpu", weights_only=True)
        online.load_state_dict(b["online"])
        target.load_state_dict(b["target"])
        optimizer.load_state_dict(b["optimizer"])
        start_step, best_score, history = b["step"], b["best_score"], b["history"]
        replay.size, replay.position = b["replay_size"], b["replay_position"]
        for k in replay.data:
            replay.data[k][:replay.size] = b["replay"][k].numpy()
        rng.bit_generator.state = json.loads(b["rng"])
        replay.rng.bit_generator.state = json.loads(b["replay_rng"])
        obs, info = env.reset(options={"index": b["env_index"]})
        env.costs=tuple(b.get('env_costs',env.costs))
        for a in b["env_actions"]:
            obs, _, _, _, info = env.step(a)
        obs,info=env._observation(),env._info()
        env.np_random.bit_generator.state = json.loads(b["env_rng"])
        episode_return = b["episode_return"]
        episode_returns = b["episode_returns"]
        torch.set_rng_state(b["torch_rng"])
    tb = None
    try:
        from torch.utils.tensorboard import SummaryWriter
        tb = SummaryWriter(str(output / "tensorboard"))
    except ImportError:
        pass
    validation = indices_for(source, "policy_validation")
    validation_rng=np.random.default_rng(20261207)
    if cfg.get('validation_sampling')=='class_stratified':
        labels=np.array([source.label(i) for i in validation])
        validation=np.concatenate([validation_rng.choice(validation[labels==k],min(128,int(np.sum(labels==k))),replace=False)
                                   for k in sorted(set(labels))])
    else:
        validation = validation_rng.choice(validation, min(512, len(validation)), replace=False)
    last_loss, t0, last_step = None, time.perf_counter(), start_step

    def save_policy(path, step):
        torch.save({"state_dict": online.state_dict(), "network": network, "risk": cfg["risk"],
                    "tau": cfg["tau"], "step": step, "seed": seed, "algorithm": algorithm,
                    "cache_sha256": source.manifest["cache_sha256"]}, path)

    def save_resume(step):
        path = output / "resume.pt"
        temp = output / "resume.pt.tmp"
        torch.save({"online": online.state_dict(), "target": target.state_dict(), "optimizer": optimizer.state_dict(),
                    "step": step, "best_score": best_score, "history": history,
                    "replay": {k: torch.from_numpy(v[:replay.size].copy()) for k, v in replay.data.items()},
                    "replay_size": replay.size, "replay_position": replay.position,
                    "rng": json.dumps(rng.bit_generator.state), "replay_rng": json.dumps(replay.rng.bit_generator.state),
                    "torch_rng": torch.get_rng_state(), "env_index": env.index,
                    "env_actions": [r["action_id"] for r in env.trajectory],
                    "env_rng": json.dumps(env.np_random.bit_generator.state), "env_costs": env.costs,
                    "episode_return": episode_return, "episode_returns": episode_returns}, temp)
        temp.replace(path)

    status = "Running"
    try:
        for step in range(start_step+1, steps+1):
            if control:
                status = control()
                if status in ("Cancelled", "Paused"):
                    break
            eps = max(cfg["final_eps"], 1.-(1.-cfg["final_eps"])*step/max(1,steps*cfg["exploration_fraction"]))
            mask = env.action_masks()
            if rng.random() < eps:
                action = int(rng.choice(np.flatnonzero(mask)))
            else:
                with torch.no_grad():
                    q = action_values(online(torch.from_numpy(obs)[None]), cfg["risk"], cfg["tau"])
                    action = int(masked_argmax(q, torch.from_numpy(mask)[None]))
            next_obs, r, terminated, truncated, next_info = env.step(action)
            done = terminated or truncated
            replay.add(obs, action, r, next_obs, done, next_info["action_mask"])
            episode_return += r
            obs, info = next_obs, next_info
            if done:
                episode_returns.append(episode_return)
                episode_return = 0.
                obs, info = env.reset()
            if step >= cfg["learning_starts"] and step % cfg["train_freq"] == 0 and replay.size >= cfg["batch_size"]:
                batch = replay.sample(cfg["batch_size"])
                y = target_distribution(online, target, batch["next_obs"], batch["next_mask"],
                        batch["reward"], batch["done"], cfg["gamma"], algorithm != "dqn", cfg["risk"], cfg["tau"])
                prediction = online(batch["obs"])[torch.arange(cfg["batch_size"]), batch["action"]]
                loss = quantile_loss(prediction, y) if algorithm == "qr_dqn" else torch.nn.functional.smooth_l1_loss(prediction, y)
                if not torch.isfinite(loss):
                    raise RuntimeError("Nonfinite Q loss")
                optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(online.parameters(), 10.)
                optimizer.step()
                last_loss = float(loss.detach())
            if step % cfg["target_update_interval"] == 0:
                target.load_state_dict(online.state_dict())
            last_step = step
            if step % cfg.get('validation_interval',1000) == 0 or step == steps:
                policy = NeuralPolicy(online, cfg["risk"], cfg["tau"])
                evaluation_env={k:v for k,v in cfg.get('env_config',{}).items() if k not in ('sampling','class_reward_weights','cost_randomization')}
                if cfg.get('validation_backend')=='batch':
                    from ..experiments.batch_evaluation import evaluate_batch
                    result,validation_rows=evaluate_batch(policy,source,validation,cfg['budget'],reward,env_config=evaluation_env)
                else:
                    result, validation_rows, _ = evaluate(policy, source, validation, cfg["budget"], reward,env_config=evaluation_env)
                score = result["average_reward"]
                if cfg.get('selection_metric')=='class_mean_utility':
                    score=float(np.mean([np.mean([r['reward'] for r in validation_rows if r['label']==k]) for k in sorted({r['label'] for r in validation_rows})]))
                if score > best_score:
                    best_score = score
                    save_policy(output / "best.pt", step)
                row = {"step": step, "epsilon": eps, "q_loss": last_loss,
                       "episode_reward": float(np.mean(episode_returns[-200:])) if episode_returns else None,
                       "validation": result,"selection_score":score, "elapsed_seconds": time.perf_counter()-t0}
                history.append(row)
                write(output / "history.json", history)
                save_resume(step)
                if step in (1000, 2000, 5000, 10000, 25000, 50000, 100000, 250000, 500000) or step == steps:
                    save_policy(output / f"step_{step}.pt", step)
                if tb:
                    for k,v in dict(loss=last_loss, epsilon=eps, validation_utility=score,
                                    validation_coverage=result["coverage"], episode_reward=row["episode_reward"]).items():
                        if v is not None:
                            tb.add_scalar(k, v, step)
                if callback:
                    callback(row)
                print(f"{algorithm} seed={seed} step={step} validation utility={score:.4f}", flush=True)
        if last_step == steps:
            status = "Completed"
        # Full replay and RNG state are atomically checkpointed at each validation point.
        save_resume(last_step)
        save_policy(output / "last.pt", last_step)
        if not (output / "best.pt").exists():
            save_policy(output / "best.pt", last_step)
        result = {"status": status, "algorithm": algorithm, "seed": seed, "step": last_step,
                  "best_validation_utility": best_score if np.isfinite(best_score) else None,
                  "checkpoint_sha256": sha256(output / "best.pt"), "elapsed_seconds": time.perf_counter()-t0}
        write(output / "result.json", result)
        return result
    finally:
        if tb:
            tb.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--algorithm", default="double_dqn", choices=["dqn", "double_dqn", "dueling_double_dqn", "qr_dqn"])
    p.add_argument("--steps", type=int, default=25000)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--output", type=Path)
    p.add_argument("--resume", action="store_true")
    a = p.parse_args()
    train(EvidenceCache.load(), a.output or ARTIFACTS / "runs" / f"{a.algorithm}_seed{a.seed}_{a.steps}",
          a.algorithm, a.steps, a.seed, resume=a.resume)


if __name__ == "__main__":
    main()
