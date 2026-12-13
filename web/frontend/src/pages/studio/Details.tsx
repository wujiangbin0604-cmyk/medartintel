import React, { useState, useEffect } from 'react';
import { Link } from '@umijs/max';
import { App } from 'antd';
import { ArrowRightOutlined, PushpinOutlined, DownloadOutlined, CloseOutlined } from '@ant-design/icons';
import { api } from '@/services/api';
import { MODEL_LABELS, type BeatDetail, type Prediction } from '@/types/ecg';
import { CLASS_COLORS } from '@/design';
import { disagreement, type Transport } from './Trace';

function shape(values: number[], min: number, span: number) {
  return values
    .map(
      (v, i) =>
        (i ? 'L' : 'M') +
        ((i * 420) / (values.length - 1)).toFixed(1) +
        ' ' +
        (130 - (120 * (v - min)) / span).toFixed(2),
    )
    .join(' ');
}
function Strip({ beats, filtered = false }: { beats: BeatDetail[]; filtered?: boolean }) {
  const series = filtered
    ? [beats[0].raw_amplitude_mv, beats[0].filtered_amplitude_mv]
    : beats.map((b) => b.raw_amplitude_mv);
  const values = series.flat();
  const low = Math.min(...values),
    high = Math.max(...values);
  const span = Math.max(0.01, high - low);
  return (
    <div className="strip">
      <svg
        viewBox="0 0 420 140"
        preserveAspectRatio="none"
        role="img"
        aria-label={filtered ? '原始信号与滤波信号' : '按标注点对齐的心拍波形'}
      >
        <path d="M180 0 V140" stroke="#9facc2" strokeDasharray="4 4" />
        {series.map((v, i) => (
          <path
            key={i}
            d={shape(v, low, span)}
            fill="none"
            stroke={i === 0 ? '#1356f4' : filtered ? '#82949f' : '#e04682'}
            strokeWidth={i === 0 ? 2 : 1.5}
            vectorEffect="non-scaling-stroke"
          />
        ))}
      </svg>
      <div className="strip-ticks">
        <span>−0.3 s</span>
        <span>0</span>
        <span>+0.4 s</span>
      </div>
      <small>
        {low.toFixed(2)} ~ {high.toFixed(2)} mV
      </small>
    </div>
  );
}
const prob = (p: Prediction) => (100 * p.class_probabilities[p.predicted_class]).toFixed(1) + '%';

export function ExportReport({ player: p }: { player: Transport }) {
  const [busy, setBusy] = useState(false);
  const { message } = App.useApp();
  const id = p.current?.annotation_sample;
  const { record_id, task } = p.segment;
  const [pending, setPending] = useState<AbortController>();
  useEffect(() => () => pending?.abort(), [pending]);
  async function save() {
    if (id === undefined || busy) return;
    const controller = new AbortController();
    setPending(controller);
    setBusy(true);
    try {
      const report = await api.analysisReport(record_id, id, task, 'cnn_1d', controller.signal);
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(
        new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }),
      );
      const a = document.createElement('a');
      a.href = url;
      a.download = report.filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1200);
      message.success('已导出记录 ' + record_id + ' 的心拍报告');
    } catch (e) {
      if (!controller.signal.aborted) message.error((e as Error).message);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  return (
    <button
      className="studio-btn"
      onClick={save}
      disabled={busy || p.playing || !p.current?.prediction_eligible}
    >
      <DownloadOutlined aria-hidden="true" />
      {busy ? '正在导出' : '导出报告'}
    </button>
  );
}

export function Details({
  player: p,
  toReplay,
  children,
}: {
  player: Transport;
  toReplay: string;
  children: React.ReactNode;
}) {
  const [detail, setDetail] = useState<BeatDetail>();
  const [error, setError] = useState('');
  const [pins, setPins] = useState<BeatDetail[]>([]);
  const [overlay, setOverlay] = useState(false);
  const [retry, setRetry] = useState(0);
  const id = p.current?.annotation_sample;
  const { record_id, task, waveform } = p.segment;
  const cnn = p.current?.predictions?.find((a) => a.model_id === 'cnn_1d');
  const pinned = pins.some((b) => b.annotation_sample === id);
  const selected = detail?.annotation_sample === id ? detail : undefined;
  useEffect(() => {
    setError('');
    setDetail(undefined);
    if (id === undefined || p.playing) return;
    const c = new AbortController();
    api
      .beat(record_id, id, task, waveform.lead_name, c.signal)
      .then((b) => {
        if (!c.signal.aborted) setDetail(b);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [id, record_id, task, waveform.lead_name, p.playing, retry]);
  function remove(sample: number) {
    setPins((old) => old.filter((a) => a.annotation_sample !== sample));
    setOverlay(false);
  }
  return (
    <>
      <div className="analysis-row">
        <section className="studio-panel">{children}</section>
        <section className="studio-panel inspector">
          <div className="panel-top">
            <h2>选中心拍</h2>
            <strong>{p.current ? p.current.time_seconds.toFixed(3) + ' s' : '—'}</strong>
          </div>
          <div className="detail-zone">
            {p.playing ? (
              <span>暂停回放可查看原始与滤波信号</span>
            ) : !p.current ? (
              <span>选择波形上的心拍</span>
            ) : error ? (
              <span>
                {error} <button onClick={() => setRetry((i) => i + 1)}>重试</button>
              </span>
            ) : selected ? (
              <>
                <div className="strip-legend">
                  <span>原始信号</span>
                  <span>滤波信号</span>
                </div>
                <Strip beats={[selected]} filtered />
              </>
            ) : (
              <span>正在读取心拍…</span>
            )}
          </div>
          <div className="inspector-line">
            专家标注{' '}
            <b style={{ background: CLASS_COLORS[p.current?.aami_label || 'other'] }}>
              {p.current?.aami_label ?? '—'}
            </b>
          </div>
          <div className="inspector-line">
            1D-CNN 预测{' '}
            {cnn ? (
              <>
                <b style={{ background: CLASS_COLORS[cnn.predicted_class] }}>{cnn.predicted_class}</b>
                {prob(cnn)}
              </>
            ) : (
              <small>{p.current?.prediction_unavailable_reason || '暂无结果'}</small>
            )}
          </div>
          <div className="inspector-ops">
            <button
              className="studio-btn"
              disabled={!selected || p.playing || pinned || pins.length === 2}
              onClick={() => selected && setPins((old) => [...old, selected])}
            >
              <PushpinOutlined aria-hidden="true" />
              {pinned ? '已固定' : pins.length === 2 ? '已满两拍' : '固定心拍'}
            </button>
            {cnn && (
              <Link to={toReplay} className="studio-btn primary">
                对比三个模型 <ArrowRightOutlined aria-hidden="true" />
              </Link>
            )}
          </div>
        </section>
      </div>
      <section className="studio-panel pins">
        <div className="panel-top">
          <h2>
            已固定的心拍 <small>{pins.length} / 2</small>
          </h2>
          {pins.length === 2 && (
            <button className="studio-btn" onClick={() => setOverlay(!overlay)}>
              {overlay ? '分开查看' : '叠加对比'}
            </button>
          )}
        </div>
        {!pins.length ? (
          <p>选中心拍后点击「固定心拍」，可将两拍按专家标注位置对齐，比较波形。</p>
        ) : (
          <div className="pins-body">
            {pins.map((b, i) => (
              <div key={b.annotation_sample} className="pin">
                <button className="pin-ref" onClick={() => p.seek(b.time_seconds)}>
                  {i ? 'B' : 'A'} · {b.aami_label}
                  <small>{b.time_seconds.toFixed(3)} s</small>
                </button>
                {!overlay && <Strip beats={[b]} />}
                <button
                  aria-label={'移除心拍 ' + (i ? 'B' : 'A')}
                  onClick={() => remove(b.annotation_sample)}
                >
                  <CloseOutlined aria-hidden="true" />
                </button>
              </div>
            ))}
            {overlay && <Strip beats={pins} />}
          </div>
        )}
      </section>
    </>
  );
}

export function Comparison({ player: p }: { player: Transport }) {
  const beat = p.current;
  const predictions = beat?.predictions ?? [];
  return (
    <section className="studio-panel compare">
      <div className="panel-top">
        <h2>同一心拍，三种预测</h2>
        <div>
          专家标注{' '}
          <strong style={{ color: CLASS_COLORS[beat?.aami_label || 'other'] }}>
            {beat?.aami_label ?? '—'}
          </strong>
        </div>
      </div>
      {predictions.length === 3 && beat ? (
        <>
          <div className="compare-note">
            {beat.time_seconds.toFixed(3)} s　{disagreement(beat) ? '模型分歧' : '模型一致'}
            　·　各模型预测类别的概率
          </div>
          {predictions.map((row) => {
            const color = (
              { S: '#bd8aff', N: '#55aaff', V: '#ff81ba', F: '#35e4cc' } as Record<string, string>
            )[row.predicted_class];
            return (
              <div className="model-row" key={row.model_id}>
                <span>{MODEL_LABELS[row.model_id]}</span>
                <b style={{ color, borderColor: color }}>{row.predicted_class}</b>
                <div className="model-track">
                  <i style={{ background: color, width: prob(row) }} />
                </div>
                <strong>{prob(row)}</strong>
              </div>
            );
          })}
        </>
      ) : (
        <p>{beat?.prediction_unavailable_reason || '播放或选择一拍，查看模型输出。'}</p>
      )}
    </section>
  );
}
