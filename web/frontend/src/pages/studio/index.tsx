import React, { useEffect, useState } from 'react';
import { Link, useLocation } from '@umijs/max';
import { App } from 'antd';
import {
  ArrowRightOutlined,
  PlayCircleOutlined,
  HistoryOutlined,
  FullscreenOutlined,
  FullscreenExitOutlined,
  LeftOutlined,
  RightOutlined,
} from '@ant-design/icons';
import { api, request } from '@/services/api';
import type { PlaybackSegment, RecordSummary, TaskName } from '@/types/ecg';
import type { ResearchData } from '@/components/Research';
import Heart from './Heart';
import Header from './Header';
import { Trace, useTransport } from './Trace';
import { Comparison, Details, ExportReport } from './Details';
import './index.less';

const WINDOW = 10;
type Selection = { record: string; lead: string; start: number; task: TaskName };
function initialSelection(params: URLSearchParams): Selection {
  const record = params.get('record') || '200';
  const start = Number(params.get('start') ?? 6);
  return {
    record: /^\d{3}$/.test(record) ? record : '200',
    lead: params.get('lead') || 'MLII',
    start: Number.isInteger(start) && start >= 0 && start <= 1800 ? start : 6,
    task: params.get('task') === 'nv' ? 'nv' : 'nsvf',
  };
}
function query(s: Selection, sample?: number) {
  const q = new URLSearchParams({ record: s.record, lead: s.lead, start: String(s.start), task: s.task });
  if (sample !== undefined) q.set('sample', String(sample));
  return '?' + q.toString();
}
function Hero({
  total,
  records,
  models,
  analysis,
  replay,
}: {
  total?: number;
  records?: number;
  models?: number;
  analysis: string;
  replay: string;
}) {
  return (
    <section className="studio-hero">
      <div className="hero-copy">
        <svg width="102" height="36" viewBox="0 0 102 36" aria-hidden="true">
          <path
            d="M2 22H25L31 16L38 29L47 3L52 33L58 20H68Q74 13 80 22H100"
            fill="none"
            stroke="currentColor"
            strokeWidth="2.5"
            strokeLinejoin="round"
          />
        </svg>
        <h1>
          从一段心电
          <br />
          看懂 AI 如何判断
        </h1>
        <p>回放心拍，查看标注，对比三种模型的预测。</p>
        <div className="hero-ops">
          <Link className="studio-btn primary" to={analysis}>
            开始分析 <ArrowRightOutlined aria-hidden="true" />
          </Link>
          <Link className="studio-btn" to={replay}>
            <PlayCircleOutlined aria-hidden="true" />
            观看演示
          </Link>
        </div>
        <Link className="hero-numbers" to="/dashboard" aria-label="查看项目数据总览">
          <span>
            <b>{records ?? '—'}</b> 条记录
          </span>
          <span>
            <b>{total?.toLocaleString('en-US') ?? '—'}</b> 个心拍
          </span>
          <span>
            <b>{models ?? '—'}</b> 个模型
          </span>
        </Link>
      </div>
      <Heart />
    </section>
  );
}
function Fullscreen() {
  const { message } = App.useApp();
  const [full, setFull] = useState(!!document.fullscreenElement);
  useEffect(() => {
    const sync = () => setFull(!!document.fullscreenElement);
    document.addEventListener('fullscreenchange', sync);
    return () => document.removeEventListener('fullscreenchange', sync);
  }, []);
  if (!document.fullscreenEnabled) return null;
  return (
    <button
      className="studio-btn"
      onClick={async () => {
        try {
          if (document.fullscreenElement) await document.exitFullscreen();
          else await document.documentElement.requestFullscreen();
        } catch {
          message.warning('浏览器未允许全屏，可用 F11 切换。');
        }
      }}
    >
      {full ? <FullscreenExitOutlined aria-hidden="true" /> : <FullscreenOutlined aria-hidden="true" />}
      {full ? '退出全屏' : '全屏演示'}
    </button>
  );
}
function Player({
  page,
  segment,
  config,
  sample,
  controls,
  onSample,
}: {
  onSample: (id: number | null) => void;
  page: string;
  segment: PlaybackSegment;
  config: Selection;
  sample: number | null;
  controls: React.ReactNode;
}) {
  const p = useTransport(segment, sample, page);
  const active = p.current?.annotation_sample;
  useEffect(() => {
    onSample(active ?? null);
  }, [active, onSample]);
  const q = query(config, active);
  const analysis = '/analysis' + q;
  const replay = '/replay' + q;
  if (page === '/')
    return (
      <section className="studio-panel home-player">
        <div className="panel-top">
          <h2>试选一拍</h2>
          {controls}
        </div>
        <Trace player={p} home toAnalysis={analysis} />
      </section>
    );
  if (page === '/replay')
    return (
      <>
        <div className="studio-heading">
          <h1>模型分歧回放</h1>
          <Link to={analysis}>
            查看当前心拍 <ArrowRightOutlined aria-hidden="true" />
          </Link>
          <Fullscreen />
        </div>
        <div className="actions-row">
          {controls}
          <strong>本段 {p.cues.length} 处分歧</strong>
        </div>
        <section className="replay-plot">
          <Trace player={p} replay toAnalysis={analysis} />
        </section>
        <Comparison player={p} />
      </>
    );
  return (
    <>
      <div className="studio-heading">
        <h1>心拍分析</h1>
        <Link to={'/ai-detection' + q + '&time=' + (p.current?.time_seconds ?? p.start)}>
          完整工作台 <ArrowRightOutlined aria-hidden="true" />
        </Link>
        <ExportReport player={p} />
      </div>
      <div className="actions-row">{controls}</div>
      <Details player={p} toReplay={replay}>
        <Trace player={p} toAnalysis={analysis} />
      </Details>
    </>
  );
}

function Studio({ page, params }: { page: string; params: URLSearchParams }) {
  const home = page === '/',
    replay = page === '/replay';
  const [s, setSelection] = useState(() => initialSelection(params));
  const [sample, setSample] = useState(() => (params.has('sample') ? Number(params.get('sample')) : null));
  const [records, setRecords] = useState<RecordSummary[]>([]);
  const [models, setModels] = useState<number>();
  const [total, setTotal] = useState<number>();
  const [segment, setSegment] = useState<PlaybackSegment>();
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);
  const selected = records.find((r) => r.record_id === s.record);
  const max = Math.max(0, Math.floor((selected?.duration_seconds ?? 1800) - WINDOW));
  useEffect(() => {
    window.scrollTo(0, 0);
    const c = new AbortController();
    const options = { signal: c.signal };
    request<{ models_loaded: number }>('/api/health', options)
      .then((d) => setModels(d.models_loaded))
      .catch(() => {
        if (!c.signal.aborted) setModels(0);
      });
    request<{ records: RecordSummary[] }>('/api/ecg/records', options)
      .then((d) => {
        setRecords(d.records);
        setSelection((old) => {
          const row = d.records.find((r) => r.record_id === old.record) ?? d.records[0];
          return {
            ...old,
            record: row.record_id,
            lead: row.signal_names.includes(old.lead) ? old.lead : row.signal_names[0],
            start: Math.min(old.start, Math.floor(row.duration_seconds - WINDOW)),
          };
        });
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    if (home)
      request<ResearchData>('/api/research/summary', options)
        .then((d) => {
          setTotal(
            d.splits
              .filter((r) => r.dataset === 'N/S/V/F' && ['N', 'S', 'V', 'F'].includes(r.class))
              .reduce((n, r) => n + Number(r.sample_count), 0),
          );
        })
        .catch(() => setTotal(undefined));
    return () => c.abort();
  }, [home, retry]);
  useEffect(() => {
    if (!selected) return;
    const c = new AbortController();
    setError('');
    api
      .playback(
        s.record,
        s.start,
        WINDOW,
        s.task,
        ['cnn_1d', 'random_forest', 'logistic_regression'],
        s.lead,
        c.signal,
      )
      .then((d) => {
        if (!c.signal.aborted) setSegment(d);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(e.message);
      });
    return () => c.abort();
  }, [s, selected]);
  function change(patch: Partial<Selection>) {
    setSegment(undefined);
    setSample(null);
    setSelection({ ...s, ...patch });
  }
  const controls = (
    <div className="control-line studio-filters">
      <select
        aria-label="记录"
        value={s.record}
        onChange={(e) => {
          const row = records.find((r) => r.record_id === e.target.value)!;
          change({
            record: row.record_id,
            lead: row.signal_names.includes('MLII') ? 'MLII' : row.signal_names[0],
            start: Math.min(s.start, Math.floor(row.duration_seconds - WINDOW)),
          });
        }}
      >
        {records.map((r) => (
          <option value={r.record_id} key={r.record_id}>
            记录 {r.record_id}
            {r.model_inference_available ? '' : ' · 仅浏览'}
          </option>
        ))}
      </select>
      <select aria-label="导联" value={s.lead} onChange={(e) => change({ lead: e.target.value })}>
        {selected?.signal_names.map((l) => (
          <option key={l} value={l}>
            {l}
          </option>
        ))}
      </select>
      {!home && (
        <>
          <div className="task-pick">
            {(['nv', 'nsvf'] as TaskName[]).map((t) => (
              <button
                key={t}
                aria-pressed={s.task === t}
                onClick={() => {
                  if (t !== s.task) change({ task: t });
                }}
              >
                {t === 'nv' ? '二分类' : '四分类'}
              </button>
            ))}
          </div>
          <div className="window-step">
            <button
              aria-label="上一段"
              disabled={s.start === 0}
              onClick={() => change({ start: Math.max(s.start - WINDOW, 0) })}
            >
              <LeftOutlined aria-hidden="true" />
            </button>
            <span>
              {s.start} – {s.start + WINDOW} s
            </span>
            <button
              aria-label="下一段"
              disabled={s.start >= max}
              onClick={() => change({ start: Math.min(s.start + WINDOW, max) })}
            >
              <RightOutlined aria-hidden="true" />
            </button>
          </div>
        </>
      )}
      <span className="history-note">
        <HistoryOutlined aria-hidden="true" />
        历史回放
      </span>
    </div>
  );
  const q = query(s);
  return (
    <div className={'ecg-studio ' + (home ? 'is-home' : replay ? 'is-dark' : 'is-light')}>
      <Header
        page={page}
        query={query(s, sample ?? undefined)}
        replayQuery={q}
        online={models === undefined ? undefined : models > 0}
      />
      <main className="studio-width">
        {home && (
          <Hero
            records={records.length || undefined}
            models={models}
            total={total}
            analysis={'/analysis' + query(s, sample ?? undefined)}
            replay={'/replay' + q}
          />
        )}
        {error ? (
          <section className="studio-panel studio-wait" role="alert">
            {error}
            <button
              className="studio-btn"
              onClick={() => {
                setError('');
                setRetry((n) => n + 1);
              }}
            >
              重新加载
            </button>
            <button
              className="studio-btn"
              onClick={() => {
                setError('');
                change({ record: '200', lead: 'MLII', start: 6 });
              }}
            >
              返回记录 200
            </button>
          </section>
        ) : segment ? (
          <Player
            key={q}
            page={page}
            segment={segment}
            config={s}
            sample={sample}
            controls={controls}
            onSample={setSample}
          />
        ) : (
          <section className="studio-panel studio-wait" role="status">
            <span />
            正在读取历史片段…
          </section>
        )}
        <footer>
          <span>MIT-BIH 心律失常数据库</span>
          <span>历史记录 · 仅供科研与教学</span>
        </footer>
      </main>
    </div>
  );
}
export default function StudioPage() {
  const { pathname, search } = useLocation();
  return <Studio key={pathname + search} page={pathname} params={new URLSearchParams(search)} />;
}
