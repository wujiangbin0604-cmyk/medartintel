"""Replot frozen NSVF studies from row-level artifacts; no training or API calls.

Every CSV stores the actual rows contributing to that figure. The catalog records
source digests, filters, aggregation units and the interpretation of missing data.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MaxNLocator
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
ORIGINAL = Path('D:/MedArtIntel_V7')
PUBLIC = Path('D:/ECG-Experience-Runs/github_main_f7e38a9_20261210')
OUT = ROOT / 'paper/v7/figures/protocol'
CATALOG: list[dict] = []
COLORS = ['#1f77b4', '#e1812c', '#3b9277', '#c44e52', '#8172b2', '#5b9ea6',
          '#937860', '#da8bc3', '#8c8c8c', '#a6a937', '#39737c']
plt.rcParams.update({
    'font.family': 'DejaVu Sans', 'font.size': 9.2, 'axes.titlesize': 10,
    'axes.labelsize': 9.2, 'xtick.labelsize': 8.7, 'ytick.labelsize': 8.7,
    'legend.fontsize': 8.7, 'figure.dpi': 120, 'savefig.dpi': 300,
    'axes.spines.top': False, 'axes.spines.right': False,
    'axes.grid': True, 'grid.alpha': .18, 'axes.axisbelow': True,
    'svg.fonttype': 'none', 'pdf.fonttype': 42,
})


def load(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def sha(path: Path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def finish(fig, name, rows, sources, *, replaces, title, caption, filters, aggregation, limitations):
    OUT.mkdir(parents=True, exist_ok=True)
    rows.to_csv(OUT / (name + '.csv'), index=False, encoding='utf-8-sig')
    fig.canvas.draw()
    # Matplotlib retains tick Text objects outside the active limits; those are
    # not painted by Axis.draw and must not be mistaken for clipped labels.
    inactive_ticks = set()
    for ax in fig.axes:
        lo, hi = sorted(ax.get_xlim())
        inactive_ticks.update(t for t in ax.get_xticklabels() if not lo - 1e-9 <= t.get_position()[0] <= hi + 1e-9)
        lo, hi = sorted(ax.get_ylim())
        inactive_ticks.update(t for t in ax.get_yticklabels() if not lo - 1e-9 <= t.get_position()[1] <= hi + 1e-9)
    texts = [x for x in fig.findobj(matplotlib.text.Text) if x.get_visible() and x.get_text() and x not in inactive_ticks]
    assert min(t.get_fontsize() for t in texts) >= 8.5, name
    width, height = fig.canvas.get_width_height()
    renderer = fig.canvas.get_renderer()
    outside = []
    for t in texts:
        box = t.get_window_extent(renderer)
        if box.x0 < -2 or box.y0 < -2 or box.x1 > width + 2 or box.y1 > height + 2:
            outside.append(t.get_text())
    assert not outside, (name, outside)
    fig.savefig(OUT / (name + '.png'), facecolor='white')
    fig.savefig(OUT / (name + '.svg'), facecolor='white')
    groupby = {'nsvf_performance_cost': ['method'], 'nsvf_ablation': ['method'],
               'nsvf_error_penalty': ['alpha'], 'nsvf_risk_criteria': ['scope', 'risk', 'tau'],
               'nsvf_knowledge_probes': ['condition', 'concept'],
               'nsvf_incart_transfer': [], 'nsvf_cost_shift': ['multiplier', 'group']}[name]
    metric_columns = [c for c in ['macro_f1', 'coverage', 'selective_risk', 'average_tool_cost',
                      'average_cost', 'mean_reward', 'risk_error', 'auroc', 'incremental_auroc_over_raw'] if c in rows]
    display_values = []
    if groupby:
        for key, group in rows.groupby(groupby, dropna=False, sort=True):
            if not isinstance(key, tuple):key = (key,)
            value = dict(zip(groupby, key));value['row_count'] = len(group)
            for metric in metric_columns:
                values = group[metric].dropna()
                value[metric] = {'mean': float(values.mean()) if len(values) else None, 'valid_rows': len(values)}
            display_values.append(value)
    item = {
        'id': name, 'title': title, 'protocol': 'NSVF', 'replaces': replaces,
        'png': (OUT / (name + '.png')).relative_to(ROOT).as_posix(),
        'svg': (OUT / (name + '.svg')).relative_to(ROOT).as_posix(),
        'csv': (OUT / (name + '.csv')).relative_to(ROOT).as_posix(),
        'source_sha256': {str(p): sha(p) for p in sorted(set(sources))},
        'filter': filters, 'aggregation': aggregation, 'caption_suggestion': caption,
        'groupby': groupby, 'display_values': display_values,
        'limitations': limitations, 'csv_rows': len(rows), 'width_inches': 6.35,
        'height_inches': fig.get_size_inches()[1], 'minimum_text_pt': min(t.get_fontsize() for t in texts),
        'all_text_inside_canvas': True, 'raw_experiments_unchanged': True,
    }
    item['output_sha256'] = {suffix: sha(OUT / (name + '.' + suffix)) for suffix in ['png', 'svg', 'csv']}
    CATALOG.append(item)
    plt.close(fig)


METHODS = ['B01_LR', 'B02_RF', 'B03_CNN', 'B04_Fusion', 'B08_Rule', 'B09_Greedy',
           'B10_Supervised', 'M_dqn', 'M_double_dqn', 'M_qr_dqn', 'M_cvar_qr_dqn']
LABELS = ['LR', 'RF', 'CNN', 'Fusion', 'Rule', 'Greedy', 'Supervised',
          'DQN', 'Double DQN', 'QR-DQN', 'CVaR (infer.)']


def cost_performance():
    source = PUBLIC / 'results/rl_agent/formal_summary/method_outer_seed.csv'
    df = pd.read_csv(source)
    df['source_file'] = str(source);df['source_csv_line'] = df.index + 2
    df = df[(df.protocol == 'nsvf') & df.method.isin(METHODS)].copy()
    assert len(df) == 135 and df.status.eq('Completed').all()
    means = df.groupby('method')[['macro_f1', 'coverage', 'average_tool_cost']].mean()
    fig, (ax, cov) = plt.subplots(1, 2, figsize=(6.35, 4.6), gridspec_kw={'width_ratios': [1.6, 1]})
    fig.subplots_adjust(left=.10, right=.98, top=.88, bottom=.35, wspace=.46)
    handles = []
    for i, (method, label) in enumerate(zip(METHODS, LABELS)):
        part = df[df.method == method]
        ax.scatter(part.average_tool_cost, part.macro_f1, color=COLORS[i], s=11, alpha=.28, linewidths=0)
        m = means.loc[method]
        ax.scatter(m.average_tool_cost, m.macro_f1, color=COLORS[i], s=46, edgecolors='white', linewidths=.6, zorder=4)
        handles.append(Line2D([], [], marker='o', ls='', color=COLORS[i], label=label, markersize=5))
    ax.set(xlabel='Normalized tool cost / beat', ylabel='Accepted macro-F1', ylim=(.05, .83), xlim=(-.012, .42))
    ax.set_title('(a) Run values and method means', loc='left', pad=9)
    cov.barh(np.arange(len(METHODS)), means.loc[METHODS, 'coverage'], color=COLORS, alpha=.86)
    cov.set_yticks(np.arange(len(METHODS)), LABELS)
    cov.invert_yaxis()
    cov.set(xlabel='Coverage (all beats)', xlim=(0, 1.05))
    cov.set_title('(b) Native coverage', loc='left', pad=9)
    fig.suptitle('NSVF performance, acquisition cost and coverage', y=.985, fontsize=10.3)
    fig.legend(handles=handles, ncol=3, loc='lower center', bbox_to_anchor=(.5, .05), frameon=False,
               columnspacing=1.15, handletextpad=.4)
    fig.text(.5, .015, 'CVaR: macro-F1 is defined in only 1 of 25 runs.', ha='center', fontsize=8.7)
    finish(fig, 'nsvf_performance_cost', df, [source], replaces='V2_Fig22',
           title='NSVF成本、接受Macro-F1与覆盖率',
           caption='NSVF正式外层评价的性能—成本分布及原生覆盖率。小点为单次外层—种子运行，大点为方法运行均值；固定方法5次、学习策略25次。右图覆盖率以每次运行全部外层心拍为分母。CVaR推理策略的接受Macro-F1仅1/25次具有定义，未定义值不补零。',
           filters='method_outer_seed.csv: protocol=nsvf; selected eleven methods; status=Completed; 135 rows.',
           aggregation='Small points are raw run rows; large points and coverage bars are equal-run arithmetic means. Macro-F1 excludes undefined runs only; coverage retains all runs. No NSV rows and no patient-level confidence interval.',
           limitations='Axes combine conditional classification quality with cost; coverage must be read jointly. Repeated seeds share the same 37 patient groups. The CVaR main-table arm changes inference, not training.')


ABLATION_NAMES = {
    'A00_full': 'Full (reused)', 'A01_without_RR': 'No RR / Fusion',
    'A02_without_disagreement': 'No disagreement', 'A03_without_quality': 'No quality',
    'A04_without_morphology': 'No morphology', 'A05_without_cost': 'Hidden cost',
    'A06_without_abstention': 'No abstention', 'A07_without_calibration_features': 'Uncalibrated input',
    'A08_without_budget_feature': 'No budget feature', 'A09_without_availability_features': 'No availability',
    'A10_fixed_order': 'Fixed order', 'A11_single_classifier': 'Single classifier',
    'A12_without_balanced_training': 'Unbalanced sampler',
}


def ablations():
    sources, records = [], []
    for fold in range(5):
        folder = ORIGINAL / f'results/rl_agent/ablations_v2/nsvf/fold{fold}'
        for p in sorted(folder.glob('*/evaluation/metrics.json')):
            row = load(p)
            assert row['protocol'] == 'nsvf' and row['seed'] == 42 and row['status'] == 'Completed'
            records.append({'source_file': str(p), 'source_pointer': '/', **{k: row.get(k) for k in ['protocol', 'method', 'outer_fold', 'seed', 'sample_count',
                           'patient_count', 'macro_f1', 'coverage', 'mean_reward', 'average_tool_cost']}})
            sources.append(p)
    df = pd.DataFrame(records)
    df['method'] = df['method'].replace({'A00': 'A00_full'})
    assert len(df) == 65 and df.groupby('method').size().eq(5).all(), df.groupby('method').size()
    assert set(df.method) == set(ABLATION_NAMES), sorted(set(df.method))
    order = list(ABLATION_NAMES)
    metrics = [('macro_f1', 'Accepted macro-F1'), ('coverage', 'Coverage (all beats)'), ('mean_reward', 'Mean episode utility')]
    fig, axes = plt.subplots(1, 3, figsize=(6.35, 4.6), sharey=True)
    fig.subplots_adjust(left=.30, right=.98, top=.86, bottom=.16, wspace=.34)
    for j, (metric, label) in enumerate(metrics):
        ax = axes[j]
        for i, method in enumerate(order):
            values = df[df.method == method][metric].dropna()
            ax.plot(values, np.full(len(values), i), 'o', color=COLORS[0], alpha=.3, ms=3)
            ax.plot(values.mean(), i, 'D', color=COLORS[1], ms=4)
        ax.axvline(df[df.method == 'A00_full'][metric].mean(), color='#666666', ls='--', lw=.8)
        ax.set_title(f'({chr(97+j)})', loc='left', pad=8)
        ax.set_xlabel(label)
        ax.xaxis.set_major_locator(MaxNLocator(3))
    axes[0].set_yticks(np.arange(len(order)), [ABLATION_NAMES[x] for x in order])
    axes[0].invert_yaxis()
    fig.suptitle('NSVF component study: independent retraining', y=.98, fontsize=10.3)
    fig.text(.5, .025, 'Circles: five outer folds, seed 42. Diamonds: equal-fold means.', ha='center', fontsize=8.7)
    finish(fig, 'nsvf_ablation', df, sources, replaces='V2_Fig25', title='NSVF独立重训消融',
           caption='NSVF组件研究。每条件在五个患者外层上以seed42评价，小圆点为折结果，菱形为等折均值，虚线为完整策略均值。完整策略复用原权重，固定顺序为非学习对照，其余11条件独立重训。图不包含事后掩蔽；总计65条评价不等于65名患者。',
           filters='Only results/rl_agent/ablations_v2/nsvf/fold*/<condition>/evaluation/metrics.json; exclude every posthoc_evaluation path; seed=42; thirteen conditions × five folds.',
           aggregation='Each dot is one full natural outer-patient evaluation. Diamonds are means of the five outer-fold values, with no patient CI. Macro-F1 denominator is accepted beats; coverage denominator is all natural outer beats.',
           limitations='Only seed42 is shown. Patient groups overlap across training fits, not across outer evaluation roles. Full and fixed-order conditions are not counted among the 110 independent retraining jobs.')


def sensitivity():
    sources, records = [], []
    for fold in range(5):
        folder = ORIGINAL / f'results/rl_agent/reward_sensitivity_v2/nsvf/fold{fold}'
        for alpha in [1., 2., 3., 5.]:
            p = folder / f'alpha_{alpha}_seed42/evaluation/metrics.json'
            row = load(p)
            assert row['protocol'] == 'nsvf' and row['seed'] == 42
            records.append({'alpha': alpha, 'source_file': str(p), 'source_pointer': '/', **{k: row.get(k) for k in ['outer_fold', 'seed', 'patient_count', 'sample_count', 'macro_f1', 'coverage', 'mean_reward', 'average_tool_cost']}})
            sources.append(p)
    df = pd.DataFrame(records)
    assert len(df) == 20
    fig, axes = plt.subplots(1, 2, figsize=(6.35, 3.6))
    fig.subplots_adjust(left=.10, right=.98, bottom=.22, top=.80, wspace=.40)
    for ax, metric, label in zip(axes, ['macro_f1', 'coverage'], ['Accepted macro-F1', 'Coverage (all beats)']):
        for fold, group in df.groupby('outer_fold'):
            ax.plot(group.alpha, group[metric], color='#aab2bc', alpha=.55, lw=.7, zorder=1)
        means = df.groupby('alpha')[metric].mean()
        ax.plot(means.index, means, 'o-', color=COLORS[0], lw=1.8, ms=4, zorder=3)
        ax.axvline(2, color='#8c8c8c', ls='--', lw=.9)
        ax.set(xlabel='Incorrect-acceptance penalty alpha', ylabel=label, xticks=[1, 2, 3, 5], ylim=(0, 1.03))
    axes[0].set_title('(a) Conditional classification', loc='left', pad=9)
    axes[1].set_title('(b) Native acceptance', loc='left', pad=9)
    fig.suptitle('NSVF independently trained error-penalty sweep', y=.97, fontsize=10.3)
    fig.text(.5, .055, 'Grey: individual outer folds. Blue: equal-fold means. Dashed: default alpha=2.', ha='center', fontsize=8.7)
    finish(fig, 'nsvf_error_penalty', df, sources, replaces='V2_Fig26', title='NSVF错误惩罚敏感性',
           caption='NSVF错误接受惩罚α的独立重训扫描。每一设置为五个患者外层的seed42结果，灰线逐折显示，蓝线为等折均值；竖虚线表示默认α＝2。分类指标使用策略接受集合，覆盖率使用全部外层心拍。预声明扫描不以外层结果选择奖励。',
           filters='NSVF only, alpha in {1,2,3,5}, fold0..4, seed42; directly read twenty evaluation/metrics.json files.',
           aggregation='Equal-fold mean of five raw run metrics at each alpha; individual fold traces retained. No NSV values, no seed replication, no reversal of already-averaged plot CSV.',
           limitations='This is the error-penalty subset of 210 registered development sensitivity jobs. It does not summarize all reward dimensions or the separate 50-run reward confirmation.')


def risk():
    source = ORIGINAL / 'results/rl_agent/risk_sensitive_v2/nsvf/summary.json'
    df = pd.DataFrame(load(source)['rows'])
    df['source_file'] = str(source);df['source_pointer'] = [f'/rows/{i}' for i in df.index]
    assert len(df) == 250 and set(df.protocol) == {'nsvf'}
    specs = [('inference_only', 'mean', 1., 'Mean'),
             *[('inference_only', 'quantile', t, f'Quantile {t:g}') for t in [.1, .2, .5, 1.]],
             *[('inference_only', 'cvar', t, f'CVaR {t:g}') for t in [.1, .2, .5, 1.]],
             ('training_and_inference', 'cvar', .2, 'Trained CVaR .2'),
             ('expected_reference', 'expected_dp', 1., 'Expected DP (n=5)')]
    formal_source = PUBLIC / 'results/rl_agent/formal_summary/method_outer_seed.csv'
    formal = pd.read_csv(formal_source)
    reference = formal[(formal.protocol == 'nsvf') & (formal.method == 'R01_ExpectedDP')].copy()
    assert len(reference) == 5
    reference['source_file'] = str(formal_source);reference['source_csv_line'] = reference.index + 2
    reference['scope'] = 'expected_reference';reference['risk'] = 'expected_dp';reference['tau'] = 1.
    reference['risk_error'] = reference.selective_risk
    df = pd.concat([df, reference], ignore_index=True)
    fig, axes = plt.subplots(1, 3, figsize=(6.35, 4.6), sharey=True)
    fig.subplots_adjust(left=.24, right=.98, bottom=.18, top=.86, wspace=.41)
    metrics = [('coverage', 'Coverage (all beats)'), ('risk_error', 'Accepted error'), ('mean_reward', 'Episode utility')]
    records = []
    for i, (scope, criterion, tau, label) in enumerate(specs):
        part = df[(df.scope == scope) & (df.risk == criterion) & np.isclose(df.tau, tau)]
        assert len(part) == (5 if scope == 'expected_reference' else 25), label
        records.extend(part.assign(condition=label).to_dict('records'))
        for ax, (metric, _) in zip(axes, metrics):
            values = part[metric].dropna()
            color = COLORS[1] if scope == 'training_and_inference' else COLORS[2] if scope == 'expected_reference' else COLORS[0]
            ax.plot(values, np.full(len(values), i), 'o', color=color, alpha=.20, ms=2.8)
            if len(values):ax.plot(values.mean(), i, 'D', color=color, ms=4)
            if metric == 'risk_error' and len(values) != (5 if scope == 'expected_reference' else 25):
                ax.text(.97, i, f'n={len(values)}', ha='right', va='center', transform=ax.get_yaxis_transform(), fontsize=8.5)
    for ax, (_, title) in zip(axes, metrics):
        ax.set_xlabel(title)
        ax.xaxis.set_major_locator(MaxNLocator(3))
    axes[0].set_yticks(np.arange(len(specs)), [s[3] for s in specs]);axes[0].invert_yaxis()
    axes[0].set_xlim(-.03, 1.04)
    fig.suptitle('NSVF risk criteria: inference versus training', y=.975, fontsize=10.3)
    fig.text(.5, .035, 'QR arms: 5 folds x 5 seeds. Expected DP: 5 folds. Empty acceptance is undefined.', ha='center', fontsize=8.7)
    finish(fig, 'nsvf_risk_criteria', pd.DataFrame(records), [source, formal_source], replaces='V2_Fig30', title='NSVF风险准则与覆盖损失',
           caption='NSVF风险准则研究。蓝色为冻结均值QR-DQN后的推理期准则变换，橙色为训练及推理均采用CVaR τ＝0.2的独立策略，绿色为期望动态规划参照。QR各条件25个外层—种子结果，期望DP为5个外层结果；圆点为运行、菱形为均值。接受错误率对空接受运行未定义，图中标出有效运行数；覆盖与效用保留全部运行。',
           filters='risk_sensitive_v2/nsvf/summary.json; ten explicit (scope,risk,tau) conditions, each five folds × five seeds, plus formal NSVF R01_ExpectedDP five-fold reference; 255 rows.',
           aggregation='Equal-run means. risk_error drops only undefined empty-acceptance metrics, with valid n shown. Coverage and reward are defined on every episode cohort. No NSV rows or averaging across risk scopes.',
           limitations='The main formal-table CVaR arm is inference-only. Trained CVaR is a separate arm. Repeated seeds share patient cohorts; lower conditional error with very low coverage is not overall safety.')


def probes():
    sources, frames = [], []
    for fold in range(5):
        p = ORIGINAL / f'results/rl_agent/representation_v2/nsvf/fold{fold}/probe_results.csv'
        frame = pd.read_csv(p);frame['source_file'] = str(p);frame['source_csv_line'] = frame.index + 2
        frames.append(frame);sources.append(p)
    all_rows = pd.concat(frames, ignore_index=True)
    policies = [('raw_observation', 'raw', 'Raw state'), ('random_seed42', 'h2', 'Random net'),
                ('early_double_dqn_seed42', 'h2', 'Early policy'), ('supervised_Q', 'h2', 'Supervised Q'),
                ('double_dqn_seed42', 'h2', 'Trained policy')]
    concepts = ['current_error', 'RR_utility', 'additional_model_utility', 'evidence_sufficiency', 'model_conflict']
    labels = ['Current error', 'RR utility', 'Extra-model utility', 'Evidence sufficiency', 'Model conflict']
    selected = []
    for policy, layer, label in policies:
        part = all_rows[(all_rows.policy == policy) & (all_rows.layer == layer) & all_rows.concept.isin(concepts)].copy()
        part['condition'] = label;selected.append(part)
    df = pd.concat(selected, ignore_index=True)
    assert len(df) == 125 and set(df.protocol) == {'nsvf'}
    fig, axes = plt.subplots(1, 2, figsize=(6.35, 4.15), sharey=True, gridspec_kw={'width_ratios': [1.3, 1]})
    fig.subplots_adjust(left=.28, right=.98, top=.80, bottom=.27, wspace=.38)
    offsets = np.linspace(-.24, .24, len(policies))
    handles = []
    for j, (_, _, label) in enumerate(policies):
        part = df[df.condition == label]
        for i, concept in enumerate(concepts):
            values = part[part.concept == concept].auroc.dropna()
            axes[0].plot(values.mean(), i + offsets[j], 'o', ms=4, color=COLORS[j])
        handles.append(Line2D([], [], marker='o', ls='', color=COLORS[j], label=label, markersize=4))
    trained = df[df.condition == 'Trained policy']
    for i, concept in enumerate(concepts):
        values = trained[trained.concept == concept].incremental_auroc_over_raw.dropna()
        axes[1].plot(values, np.full(len(values), i), 'o', color=COLORS[4], alpha=.32, ms=3)
        axes[1].plot(values.mean(), i, 'D', color=COLORS[4], ms=4)
    axes[0].set_yticks(np.arange(len(concepts)), labels);axes[0].invert_yaxis()
    axes[1].tick_params(axis='y', labelleft=False)
    axes[0].set(xlabel='Outer probe AUROC', xlim=(.45, 1.02))
    axes[1].set_xlabel('Trained minus raw AUROC')
    axes[1].axvline(0, color='#555555', lw=.9)
    axes[1].xaxis.set_major_locator(MaxNLocator(3))
    axes[0].set_title('(a) Decodability', loc='left', pad=8)
    axes[1].set_title('(b) Increment over input', loc='left', pad=8)
    stability_source = ORIGINAL / 'results/rl_agent/intervention_v2/nsvf/fold0/summary.json'
    stability = load(stability_source)['stability'];sources.append(stability_source)
    assert stability['seed_successes_of_5'] == stability['fold_successes_of_5'] == 0
    fig.suptitle('NSVF patient-independent probes, seed 42', y=.98, fontsize=10.3)
    fig.legend(handles=handles, ncol=3, loc='lower center', bbox_to_anchor=(.5, .065), frameon=False,
               columnspacing=1.0, handletextpad=.35)
    fig.text(.5, .02, 'Development stability gate: 0/5 seeds and 0/5 folds passed.', ha='center', fontsize=8.7)
    finish(fig, 'nsvf_knowledge_probes', df, sources, replaces='V2_Fig37', title='NSVF患者独立概念探针',
           caption='NSVF患者独立线性探针。左图显示原状态、随机网络、早期策略、监督Q网络及已训练Double DQN第二隐藏层的外层AUROC，均固定seed42后对五折等权平均；右图显示已训练表示相对同折原状态的AUROC增量及逐折结果。概念支持量随有效状态而变，详见配套CSV。训练侧稳定性门槛仍为0/5种子、0/5外层通过，外层AUROC不参与门槛选择。',
           filters='representation_v2/nsvf/fold*/probe_results.csv; five specified representation conditions; five binary concepts only; policy seed42 except deterministic raw/supervised controls; raw layer for input, h2 otherwise. Continuation advantage uses regression and is excluded from AUROC axes.',
           aggregation='Five outer-fold probe values averaged equally within representation/concept. Right dots are five foldwise incremental AUROCs, not nine fold/seed pooled values. Concept targets are defined offline; labels and future outcomes are not policy inputs.',
           limitations='Probe cohorts are balanced descriptive reachable-state samples, not natural prevalence performance. Their state counts are not independent patient counts. Absolute decodability does not establish an extra learned concept or causal medical knowledge.')


def external():
    source = ORIGINAL / 'results/rl_agent/external_v2/nsvf/summary.json'
    all_rows = pd.DataFrame(load(source)['rows'])
    all_rows['source_file'] = str(source);all_rows['source_pointer'] = [f'/rows/{i}' for i in all_rows.index]
    assert len(all_rows) == 31
    df = all_rows[(all_rows.method == 'T01') | ((all_rows.labels_per_class_cap == 50) & all_rows.method.isin(['T02', 'T03', 'T04', 'T05']))].copy()
    assert set(df.patient_count) == {10} and set(df.sample_count) == {53320}
    assert len(df) == 11, df[['method', 'labels_per_class_cap', 'interaction_steps']]
    fig, axes = plt.subplots(1, 2, figsize=(6.35, 3.8))
    fig.subplots_adjust(left=.10, right=.98, bottom=.28, top=.82, wspace=.38)
    names = [('T01', 'Frozen source'), ('T02', 'Base adapted'), ('T03', 'Policy fine-tuned'),
             ('T04', 'Base + policy'), ('T05', 'Scratch')]
    handles = []
    for j, (method, label) in enumerate(names):
        part = df[df.method == method].sort_values('interaction_steps')
        assert len(part) > 0
        for ax, metric in zip(axes, ['macro_f1', 'coverage']):
            if method in ['T01', 'T02']:
                ax.axhline(part[metric].iloc[0], color=COLORS[j], ls='--', lw=1.3)
            else:
                ax.plot(part.interaction_steps / 1000, part[metric], 'o-', color=COLORS[j], ms=4, lw=1.5)
        handles.append(Line2D([], [], marker='' if j < 2 else 'o', ls='--' if j < 2 else '-', color=COLORS[j], label=label, markersize=4))
    for ax, ylabel in zip(axes, ['Accepted macro-F1', 'Coverage (all beats)']):
        ax.set(xlabel='Target interaction steps (thousands)', ylabel=ylabel, xticks=[2, 10, 25])
    axes[0].set_ylim(.2, .6);axes[1].set_ylim(0, 1.01)
    fig.suptitle('NSVF transfer to held-out INCART patients', y=.98, fontsize=10.3)
    fig.legend(handles=handles, ncol=3, loc='lower center', bbox_to_anchor=(.5, .055), frameon=False,
               columnspacing=1.05, handletextpad=.4)
    fig.text(.5, .012, 'One source split / seed 42; target label cap = 50 per class (F available: 18).', ha='center', fontsize=8.7)
    finish(fig, 'nsvf_incart_transfer', df, [source], replaces='V2_Fig41', title='NSVF在INCART上的冻结与少样本迁移',
           caption='NSVF在INCART留出患者上的迁移。实际评价为10名患者、53320拍、29个F拍，源策略仅来自单外层seed42。冻结源策略及仅适配基分类器为水平参照；其余曲线使用每类最多50个目标拟合标签与预定交互预算。目标拟合F类实际仅18拍。接受Macro-F1与全部心拍覆盖率分别显示，曲线点不是独立队列。',
           filters='external_v2/nsvf/summary.json; T01 at zero-label transfer, T02–T05 with labels_per_class_cap=50; all preset 2k/10k/25k interaction steps; eleven exact rows.',
           aggregation='No averaging across protocols, label budgets, methods, folds or seeds. Each plotted point is one frozen external evaluation. Horizontal references have no policy interaction training and are not repeated data points.',
           limitations='Single source outer split and seed42, one fixed external patient partition. Shared 10 evaluation patients across every arm. No external cross-validation or clinical conclusion; the 50-per-class cap is not achieved for F.')


def cost_shift():
    source = ORIGINAL / 'results/rl_agent/cost_shift_v2/nsvf/summary.json'
    records = [{'source_file': str(source), 'source_pointer': f'/rows/{i}',
                **{k: v for k, v in row.items() if k != 'patients_metrics'}} for i, row in enumerate(load(source)['rows'])]
    df = pd.DataFrame(records)
    assert len(df) == 135 and set(df.protocol) == {'nsvf'} and set(df.patients) == {10}
    groups = [('fixed_training_cost_visible', 'Fixed cost training'), ('random_cost_visible', 'Randomized, visible'),
              ('random_cost_blind', 'Randomized, hidden'), ('target_finetuned', 'Target fine-tuned'), ('target_scratch', 'Target scratch')]
    fig, axes = plt.subplots(1, 2, figsize=(6.35, 3.8))
    fig.subplots_adjust(left=.11, right=.98, top=.82, bottom=.29, wspace=.41)
    handles = []
    for j, (group, label) in enumerate(groups):
        part = df[df.group == group]
        assert part.groupby('multiplier').size().eq(9).all()
        for ax, metric in zip(axes, ['mean_reward', 'average_cost']):
            means = part.groupby('multiplier')[metric].mean()
            ax.plot(means.index, means, 'o-', color=COLORS[j], ms=4, lw=1.5)
        handles.append(Line2D([], [], marker='o', ls='-', color=COLORS[j], label=label, markersize=4))
    for ax, label in zip(axes, ['Mean episode utility', 'Normalized tool cost / beat']):
        ax.set(xlabel='Acquisition-cost multiplier', ylabel=label, xticks=[.5, 1, 2])
    fig.suptitle('NSVF cost-environment shift on INCART', y=.98, fontsize=10.3)
    fig.legend(handles=handles, ncol=2, loc='lower center', bbox_to_anchor=(.5, .015), frameon=False,
               columnspacing=1.1, handletextpad=.35)
    finish(fig, 'nsvf_cost_shift', df, [source], replaces='V2_Fig46', title='NSVF成本环境变化',
           caption='NSVF在INCART上的工具成本环境变化。每点为三个目标工具的单独成本变动与三个策略种子共9次评价的等运行均值；五组分别保留固定成本训练、成本随机化且可见、成本随机化且隐藏、目标微调和目标从头训练。所有组共享10名外部评价患者，成本倍率不是API费用。',
           filters='cost_shift_v2/nsvf/summary.json; all 135 rows, three tools × three multipliers × five arms × three seeds; no NSV rows.',
           aggregation='Within each (multiplier,group), mean of nine raw rows (three tool-specific cost shifts × three seeds). Utility and cost refer to full natural external episode cohorts. No CI or patient-independence claim.',
           limitations='Averaging across three different shifted tools summarizes a preset environment family, not one joint simultaneous cost increase. Repeated seeds share ten external patients; no proof of general transfer efficiency.')


def main():
    before = {}
    for p in [PUBLIC / 'results/rl_agent/formal_summary/method_outer_seed.csv',
              ORIGINAL / 'results/rl_agent/external_v2/nsvf/summary.json',
              ORIGINAL / 'results/rl_agent/risk_sensitive_v2/nsvf/summary.json']:
        before[str(p)] = sha(p)
    for job in [cost_performance, ablations, sensitivity, risk, probes, external, cost_shift]:
        job()
    assert before == {p: sha(Path(p)) for p in before}
    all_sources = {path: digest for item in CATALOG for path, digest in item['source_sha256'].items()}
    assert all_sources == {p: sha(Path(p)) for p in all_sources}
    (OUT / 'catalog.json').write_text(json.dumps({'protocol': 'NSVF', 'figures': CATALOG,
        'source_integrity_checks': all_sources, 'source_integrity_preserved': True,
        'new_training_runs': 0, 'new_api_calls': 0}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'figures': len(CATALOG), 'rows': {x['id']: x['csv_rows'] for x in CATALOG},
                      'output': str(OUT), 'all_text_inside_canvas': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()
