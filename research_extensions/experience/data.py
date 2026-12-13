"""Build fresh perception models; never open the legacy test NPZ."""
from __future__ import annotations
from pathlib import Path
from time import perf_counter, process_time
import joblib
import numpy as np
import torch
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
import wfdb
from src.models.classifiers import HeartbeatCNN
from research_extensions.rhythm_fusion.src.data import event_positions
from .common import ROOT, save, read, digest


def prepare(output, config):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if (output / 'perception.json').exists():
        if read(output / 'config.json') != config:
            raise ValueError('Resume config differs. Use a new output directory.')
        return load_rows(output)
    save(output / 'config.json', config)
    source = ROOT / 'data/processed/mitdb44_nv_v1'
    arrays = []
    for part in ['train', 'val']:
        with np.load(source / f'{part}.npz', allow_pickle=False) as z:
            arrays.append({k: z[k].copy() for k in ['X_filtered', 'y', 'sample_id', 'record_id', 'subject_id', 'annotation_sample']})
    train_subjects = sorted(set(arrays[0]['subject_id']))
    rng = np.random.default_rng(config['split_seed'])
    rng.shuffle(train_subjects)
    holdouts = sorted(set(arrays[1]['subject_id']))
    rng.shuffle(holdouts)
    groups = {'fit': train_subjects[:-18], 'calibration': train_subjects[-18:-14],
              'discovery': train_subjects[-14:-6], 'validation': train_subjects[-6:], 'evaluation': holdouts}
    all_groups = sum(groups.values(), [])
    assert len(all_groups) == len(set(all_groups))
    data = {k: np.concatenate([a[k] for a in arrays]) for k in arrays[0]}
    selected = {}
    for split, patients in groups.items():
        ids = []
        for patient in patients:
            available = np.flatnonzero(data['subject_id'] == patient)
            ids.extend(rng.choice(available, min(len(available), config['beats_per_patient']), replace=False).tolist())
        selected[split] = np.array(sorted(ids), dtype=int)
    manifest = {'groups': groups, 'split_seed': config['split_seed'], 'task': ['N', 'V'],
                'legacy_test_opened': False, 'evaluation_role': 'locked development holdout; not an untouched external final test',
                'legacy_val_previously_published': True, 'split_source_sha256': digest(source / 'split_plan.json'),
                'source_sha256': {f'{s}.npz': digest(source / f'{s}.npz') for s in ['train', 'val']},
                'sample_ids': {s: data['sample_id'][idx].tolist() for s, idx in selected.items()},
                'class_counts': {s: np.bincount(data['y'][idx], minlength=2).tolist() for s, idx in selected.items()},
                'patient_independence': 'record proxy; records 201/202 grouped by existing project rule',
                'sampling': 'uniform within patient, labels not consulted; no final-test resampling'}
    save(output / 'split_manifest.json', manifest)
    fit = selected['fit']
    x = data['X_filtered'][:, 0, :]
    mean, std = float(x[fit].mean()), max(float(x[fit].std()), 1e-8)
    xn = ((x - mean) / std).astype(np.float32)
    y = data['y']
    torch.set_num_threads(2)
    torch.manual_seed(config['perception_seed'])
    start, cpu_start = perf_counter(), process_time()
    scaler = StandardScaler().fit(xn[fit])
    lr = LogisticRegression(max_iter=200, class_weight='balanced', random_state=config['perception_seed'])
    lr.fit(scaler.transform(xn[fit]), y[fit])
    rf = RandomForestClassifier(n_estimators=config['rf_trees'], max_depth=12, min_samples_leaf=2,
                               class_weight='balanced_subsample', n_jobs=2, random_state=config['perception_seed'])
    rf.fit(xn[fit], y[fit])
    cnn = HeartbeatCNN(2)
    opt = torch.optim.Adam(cnn.parameters(), lr=.001)
    counts = np.bincount(y[fit], minlength=2)
    weights = torch.tensor(len(fit) / (2 * np.maximum(counts, 1)), dtype=torch.float32)
    history = []
    for epoch in range(config['cnn_epochs']):
        order = rng.permutation(fit)
        losses = []
        cnn.train()
        for batch in np.array_split(order, max(1, int(np.ceil(len(order) / 128)))):
            logits = cnn(torch.from_numpy(xn[batch, None, :]))
            loss = torch.nn.functional.cross_entropy(logits, torch.from_numpy(y[batch]), weight=weights)
            opt.zero_grad(); loss.backward(); opt.step()
            losses.append(float(loss.detach()))
        history.append({'epoch': epoch + 1, 'loss': float(np.mean(losses))})
    cnn.eval()
    fit_seconds, fit_cpu_seconds = perf_counter() - start, process_time() - cpu_start
    joblib.dump({'lr': lr, 'scaler': scaler, 'rf': rf, 'wave_mean': mean, 'wave_std': std}, output / 'perception.joblib')
    torch.save(cnn.state_dict(), output / 'cnn.pt')
    all_idx = np.concatenate(list(selected.values()))
    p = np.zeros((len(x), 3, 2), dtype=np.float32)
    latency = []
    for model_idx in range(3):
        started = perf_counter()
        if model_idx == 0:
            pred = lr.predict_proba(scaler.transform(xn[all_idx]))
        elif model_idx == 1:
            pred = rf.predict_proba(xn[all_idx])
        else:
            with torch.inference_mode():
                pred = np.concatenate([torch.softmax(cnn(torch.from_numpy(xn[batch, None, :])), 1).numpy()
                                       for batch in np.array_split(all_idx, max(1, len(all_idx) // 256))])
        latency.append((perf_counter() - started) * 1000 / len(all_idx))
        p[all_idx, model_idx] = pred
    calibration = selected['calibration']
    calibrators = []
    calibration_diagnostics = []
    if len(set(y[calibration])) != 2:
        raise ValueError('Calibration subset lacks a class; refuse calibrated experiment')
    for j in range(3):
        raw = np.clip(p[:, j, 1], 1e-6, 1 - 1e-6)
        logit = np.log(raw / (1 - raw))[:, None]
        calibrator = LogisticRegression(C=1., random_state=0).fit(logit[calibration], y[calibration])
        calibrated = calibrator.predict_proba(logit[all_idx])[:, 1]
        calibration_diagnostics.append({'model': ['lr', 'rf', 'cnn'][j],
                                        'calibration_brier_before': float(np.mean((raw[calibration] - y[calibration]) ** 2)),
                                        'fit_scope': 'four calibration patient groups only; no threshold tuning'})
        p[all_idx, j, 1], p[all_idx, j, 0] = calibrated, 1 - calibrated
        calibrators.append(calibrator)
    joblib.dump(calibrators, output / 'calibrators.joblib')
    rr = np.zeros(len(x), dtype=np.float32)
    for rid in sorted(set(data['record_id'][all_idx])):
        ann = wfdb.rdann(str(ROOT / 'data/mitdb' / rid), 'atr')
        positions = event_positions(ann.sample, ann.symbol)
        for i in all_idx[data['record_id'][all_idx] == rid]:
            n = int(np.searchsorted(positions, data['annotation_sample'][i]))
            rr[i] = (positions[n] - positions[n-1]) / 360 if n else 0.
    for split, idx in selected.items():
        morph = np.stack([np.ptp(xn[idx], axis=1), np.std(xn[idx], axis=1), np.mean(np.abs(np.diff(xn[idx], axis=1)), axis=1)], 1)
        quality = 1 / (1 + np.std(np.diff(xn[idx], axis=1), axis=1))
        np.savez_compressed(output / f'{split}.npz', waveform=x[idx], probabilities=p[idx], label=y[idx],
                            beat_id=data['sample_id'][idx], patient_id=data['subject_id'][idx], record_id=data['record_id'][idx],
                            annotation_sample=data['annotation_sample'][idx], quality=quality, morphology=morph,
                            rr=rr[idx], latency_ms=np.tile(latency, (len(idx), 1)))
    save(output / 'perception.json', {'fit_seconds': fit_seconds, 'fit_cpu_seconds': fit_cpu_seconds,
                                    'cnn_history': history, 'wave_mean': mean, 'wave_std': std,
                                    'parameters_cnn': sum(v.numel() for v in cnn.parameters()),
                                    'calibration': calibration_diagnostics, 'batch_amortized_latency_ms': latency,
                                    'checkpoint_sha256': {p.name: digest(p) for p in [output/'perception.joblib', output/'cnn.pt', output/'calibrators.joblib']}})
    return load_rows(output)


def load_rows(output, splits=None):
    rows = {}
    for split in (splits or ['fit', 'calibration', 'discovery', 'validation', 'evaluation']):
        with np.load(Path(output) / f'{split}.npz', allow_pickle=False) as z:
            arrays = {k: z[k].copy() for k in z.files}
            rows[split] = [{k: v[i] for k, v in arrays.items()} for i in range(len(arrays['label']))]
    return rows
