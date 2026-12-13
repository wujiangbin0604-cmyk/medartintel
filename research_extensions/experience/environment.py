"""Offline replay oracle. Only step() reveals purchased model outputs."""
from __future__ import annotations
from copy import deepcopy
from dataclasses import dataclass
from time import perf_counter
import numpy as np

ACTIONS = ['lr', 'rf', 'cnn', 'morphology', 'rr', 'predict_N', 'predict_V', 'abstain']
COSTS = [.02, .08, .20, .015, .01, 0., 0., .6]


@dataclass(frozen=True)
class Reward:
    correct: float = 1.
    wrong: float = 1.
    missed_v: float = 3.
    step: float = .01
    abstention: float = .6
    max_steps: int = 6


def vector(state, advice=None):
    values = [state['quality'], state['step'] / 6, state['cost']]
    for name in ACTIONS[:3]:
        p = state['observed_predictions'].get(name)
        values.extend([float(p is not None), *(p or [0., 0.])])
    values.extend(state['morphology'] or [0., 0., 0.])
    values.extend([float(state['morphology'] is not None), state['rr'] or 0., float(state['rr'] is not None)])
    values.extend(float(a in state['actions']) for a in ACTIONS[:5])
    if advice is not None:
        values.extend(advice)
    return np.asarray(values, dtype=np.float32)


def field(state, name):
    if name in ('quality', 'step', 'cost'):
        return state[name]
    if name == 'rr':
        return state['rr']
    if name == 'disagreement':
        preds = list(state['observed_predictions'].values())
        return float(len({int(np.argmax(p)) for p in preds}) > 1) if len(preds) > 1 else None
    parts = name.split('.')
    if len(parts) == 2 and parts[0] in ACTIONS[:3]:
        p = state['observed_predictions'].get(parts[0])
        if p is None:
            return None
        return max(p) if parts[1] == 'confidence' else float(np.argmax(p)) if parts[1] == 'prediction' else None
    return None


def matches(state, conditions):
    for c in conditions:
        v = field(state, c['field'])
        if v is None:
            return False
        op, target = c['op'], c['value']
        if not {'ge': v >= target, 'le': v <= target, 'eq': v == target, 'gt': v > target, 'lt': v < target}[op]:
            return False
    return True


class ECGEnv:
    def __init__(self, row, reward=None):
        self._row = row
        self.reward = reward or Reward()
        self.state = {'quality': float(row['quality']), 'observed_predictions': {}, 'morphology': None,
                      'rr': None, 'actions': [], 'step': 0, 'cost': 0.}
        self.done, self.prediction, self.reason = False, None, ''

    def observe(self):
        return deepcopy(self.state)

    def mask(self):
        mask = np.ones(len(ACTIONS), dtype=bool)
        for i, a in enumerate(ACTIONS[:5]):
            mask[i] = a not in self.state['actions'] and self.state['step'] < self.reward.max_steps - 1
        if self.done:
            mask[:] = False
        return mask

    def step(self, action):
        if isinstance(action, str):
            action = ACTIONS.index(action)
        if not self.mask()[action]:
            raise ValueError('Invalid, repeated or post-terminal action')
        a = ACTIONS[action]
        r = -self.reward.step
        if action < 5:
            r -= COSTS[action]
            self.state['cost'] += COSTS[action]
            if action < 3:
                self.state['observed_predictions'][a] = self._row['probabilities'][action].tolist()
            elif action == 3:
                self.state['morphology'] = self._row['morphology'].tolist()
            else:
                self.state['rr'] = float(self._row['rr'])
        else:
            self.done = True
            if a == 'abstain':
                self.reason = 'abstained'
                self.state['cost'] += self.reward.abstention
                r -= self.reward.abstention
            else:
                self.prediction = action - 5
                self.reason = 'classified'
                r += self.reward.correct if self.prediction == self._row['label'] else -self.reward.wrong
                if self._row['label'] == 1 and self.prediction == 0:
                    r -= self.reward.missed_v
        self.state['step'] += 1
        self.state['actions'].append(a)
        return self.observe(), float(r), self.done


def rollout(row, policy, seed, stage='evaluation', memory=None, injection='suggestion', forced=None, reward=None):
    env = ECGEnv(row, reward)
    initial = env.observe()
    transitions, matched = [], []
    prefix = list(forced or [])
    started = perf_counter()
    retrieval_ms = 0.
    while not env.done:
        state = env.observe()
        before = perf_counter()
        advice = memory.recommend(state, env.mask()) if memory else None
        retrieval_ms += (perf_counter() - before) * 1000
        if advice:
            matched.append(advice['experience_id'])
        if prefix:
            action = prefix.pop(0)
        else:
            if getattr(policy,'auxiliary',False) and injection=='state':
                encoding=[0.]*len(ACTIONS)
                if advice:encoding[ACTIONS.index(advice['recommended_action'])]=1.
                action=policy.act_with_advice(state,env.mask(),encoding)
            else:action = policy.act(state, env.mask())
            if advice and injection == 'suggestion' and policy.rng.random() < .5:
                action = ACTIONS.index(advice['recommended_action'])
        next_state, r, done = env.step(action)
        transitions.append({'state': state, 'action': ACTIONS[action], 'reward': r,
                            'next_state': next_state, 'done': done,
                            'matched_experience': advice['experience_id'] if advice else None})
    elapsed = (perf_counter() - started) * 1000
    observed = env.state['observed_predictions']
    calls = [ACTIONS.index(a) for a in env.state['actions'] if a in ACTIONS[:3]]
    return {'trajectory_id': f"{row['beat_id']}:{policy.name}:{seed}:{stage}",
            'patient_id': row['patient_id'], 'record_id': row['record_id'], 'beat_id': row['beat_id'],
            'source_policy': policy.name, 'seed': seed, 'training_stage': stage,
            'initial_state': initial, 'actions': env.state['actions'], 'state_transitions': transitions,
            'model_predictions': observed, 'confidence_scores': {k: max(v) for k, v in observed.items()},
            'available_features': {'morphology': env.state['morphology'], 'rr': env.state['rr']},
            'ground_truth': int(row['label']), 'final_prediction': env.prediction,
            'correct': bool(env.prediction == row['label']), 'abstained': env.prediction is None,
            'total_reward': sum(t['reward'] for t in transitions), 'tool_calls': sum(a in ACTIONS[:5] for a in env.state['actions']),
            'model_calls': len(calls), 'decision_steps': len(transitions), 'inference_time_ms': elapsed,
            'replay_compute_ms': elapsed, 'cached_model_latency_ms': float(sum(row['latency_ms'][i] for i in calls)),
            'retrieval_time_ms': retrieval_ms, 'decision_cost': env.state['cost'],
            'termination_reason': env.reason, 'matched_experiences': matched,
            'measurement_note': 'Offline replay wall time; cached batched perception timings separately amortized. Cost is simulated units.'}
