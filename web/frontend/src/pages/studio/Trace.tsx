import React, { memo, useEffect, useMemo, useRef, useState } from 'react';
import {
  CaretRightOutlined,
  PauseOutlined,
  StepForwardOutlined,
  StepBackwardOutlined,
  ZoomInOutlined,
  ZoomOutOutlined,
  ExpandOutlined,
  ArrowRightOutlined,
  ForwardOutlined,
} from '@ant-design/icons';
import { Link } from '@umijs/max';
import type { BeatAnnotation, PlaybackSegment, WavePoint } from '@/types/ecg';
import { CLASS_COLORS } from '@/design';
import { PlaybackClock } from '@/utils/playbackClock';

export const disagreement = (a: BeatAnnotation) =>
  a.predictions?.length === 3 && new Set(a.predictions.map((p) => p.predicted_class)).size > 1;
const clamp = (x: number, l: number, r: number) => Math.max(l, Math.min(r, x));
export function useTransport(segment: PlaybackSegment, requested: number | null, mode: string) {
  const { start_sec: start, duration_sec: duration } = segment;
  const beats = useMemo(() => segment.annotations.filter((a) => a.within_task), [segment]);
  const cues = useMemo(() => beats.filter(disagreement), [beats]);
  const initial =
    beats.find((a) => a.annotation_sample === requested) ??
    (mode === '/replay' ? cues[0] : beats.find((a) => a.aami_label === 'V' && a.time_seconds > start + 2)) ??
    beats[0];
  const [clock] = useState(() => new PlaybackClock());
  const [time, setTime] = useState(initial?.time_seconds ?? start);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);
  const end = start + duration;
  const after = beats.findIndex((a) => a.time_seconds > time + 0.00001);
  const index = (after < 0 ? beats.length : after) - 1;
  const current: BeatAnnotation | undefined = beats[index];
  function seek(t: number) {
    const instant = clamp(t, start, end);
    setPlaying(false);
    clock.seek(instant);
    setTime(instant);
  }
  function toggle() {
    if (playing) seek(clock.time ?? time);
    else {
      const t = time >= end ? start : time;
      clock.seek(t);
      setTime(t);
      setPlaying(true);
    }
  }
  function step(dir: number) {
    const target = beats[index + dir];
    if (target) seek(target.time_seconds);
  }
  useEffect(() => {
    if (playing) return clock.start(start, end, speed, setTime, () => setPlaying(false));
  }, [playing, clock, speed, end, start]);
  return {
    clock,
    segment,
    time,
    start,
    end,
    duration,
    playing,
    toggle,
    speed,
    setSpeed,
    seek,
    step,
    beats,
    index,
    current,
    cues,
  };
}
export type Transport = ReturnType<typeof useTransport>;

const Curve = memo(function Curve({
  points,
  low,
  high,
  mini = false,
}: {
  points: WavePoint[];
  low: number;
  high: number;
  mini?: boolean;
}) {
  const path = useMemo(
    () =>
      points
        .map(
          (p, i) =>
            (i ? 'L' : 'M') +
            ((i / (points.length - 1)) * 1000).toFixed(2) +
            ' ' +
            (((high - p.amplitude_mv) / (high - low)) * 300).toFixed(2),
        )
        .join(' '),
    [points, low, high],
  );
  return (
    <svg className="studio-curve" viewBox="0 0 1000 300" preserveAspectRatio="none" aria-hidden="true">
      <path
        d={path}
        vectorEffect="non-scaling-stroke"
        strokeWidth={mini ? 1 : 1.85}
        fill="none"
        stroke="currentColor"
        strokeLinejoin="round"
      />
    </svg>
  );
});

export function Trace({
  player,
  home = false,
  replay = false,
  toAnalysis,
}: {
  player: Transport;
  home?: boolean;
  replay?: boolean;
  toAnalysis: string;
}) {
  const { time, start, duration, end, current, segment, beats, seek } = player;
  const [zoom, setZoom] = useState(1);
  const [offset, setOffset] = useState(0);
  const [hover, setHover] = useState<BeatAnnotation>();
  const area = useRef<HTMLDivElement>(null);
  const range = duration / zoom;
  const left = start + clamp(offset, 0, duration - range);
  const line = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!player.playing) return;
    return player.clock.subscribe((t) => {
      if (line.current && t !== null) line.current.style.left = ((t - left) / range) * 100 + '%';
    });
  }, [player.playing, player.clock, left, range]);
  const [narrow, setNarrow] = useState(window.innerWidth < 720);
  const points = segment.waveform.points;
  const pct = (t: number) => ((t - left) / range) * 100;
  const { low, high } = useMemo(() => {
    const values = points.map((p) => p.amplitude_mv);
    return {
      low: Math.floor(Math.min(0, ...values) * 2 - 0.3) / 2,
      high: Math.ceil(Math.max(0, ...values) * 2 + 0.6) / 2,
    };
  }, [points]);
  useEffect(() => {
    const observer = new ResizeObserver(([e]) => setNarrow(e.contentRect.width < 590));
    observer.observe(area.current!);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    if (time < left || time > left + range) setOffset(clamp(time - start - range * 0.3, 0, duration - range));
  }, [time, range, duration, start]);
  function changeZoom(value: number) {
    setZoom(value);
    setOffset(clamp(time - start - duration / (2 * value), 0, duration - duration / value));
  }
  const axisSteps = narrow ? 4 : 10;
  const visible = beats.filter((a) => a.time_seconds >= left && a.time_seconds < left + range);
  const picked = player.playing ? current : (hover ?? current);
  const pickedX = picked ? pct(picked.time_seconds) : -1;
  const pickedVisible = picked && pickedX >= 0 && pickedX < 100;
  const sampleY = (b: BeatAnnotation) => {
    const p =
      points[clamp(Math.round(((b.time_seconds - start) * points.length) / duration), 0, points.length - 1)];
    return ((high - p.amplitude_mv) / (high - low)) * 100;
  };
  const nearest = (e: React.PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const t = left + clamp((e.clientX - rect.left) / rect.width, 0, 1) * range;
    return visible.reduce<BeatAnnotation | undefined>(
      (best, a) => (!best || Math.abs(a.time_seconds - t) < Math.abs(best.time_seconds - t) ? a : best),
      undefined,
    );
  };
  return (
    <>
      {!home && !replay && (
        <div className="panel-top">
          <h2>心电波形</h2>
          <div className="control-line">
            <button aria-label="放大波形" disabled={zoom === 4} onClick={() => changeZoom(zoom * 2)}>
              <ZoomInOutlined aria-hidden="true" />
            </button>
            <button aria-label="缩小波形" disabled={zoom === 1} onClick={() => changeZoom(zoom / 2)}>
              <ZoomOutOutlined aria-hidden="true" />
            </button>
            <button aria-label="恢复全段" title="恢复全段" onClick={() => changeZoom(1)}>
              <ExpandOutlined aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
      <div className={'trace-wrap' + (home ? ' trace-small' : '')}>
        {!home && (
          <div className="trace-axis-y">
            {Array.from({ length: 5 }, (_, i) => (
              <span key={i} style={{ top: i * 25 + '%' }}>
                {Number((high - ((high - low) * i) / 4).toFixed(2))}
              </span>
            ))}
            <em>mV</em>
          </div>
        )}
        <div
          className="trace-grid"
          ref={area}
          aria-label="历史心电波形，点击选择心拍"
          role="group"
          onPointerMove={(e) => {
            const b = nearest(e);
            setHover(b);
            if (e.buttons === 1 && b) seek(b.time_seconds);
          }}
          onPointerDown={(e) => {
            const b = nearest(e);
            if (b) {
              e.currentTarget.setPointerCapture(e.pointerId);
              seek(b.time_seconds);
              setHover(b);
            }
          }}
          onPointerLeave={() => setHover(undefined)}
          onPointerUp={() => setHover(undefined)}
        >
          <div
            className="trace-inner"
            style={{ width: zoom * 100 + '%', left: (-(left - start) / range) * 100 + '%' }}
          >
            <Curve points={points} low={low} high={high} />
          </div>
          {!home &&
            visible.map((a) => {
              const x = pct(a.time_seconds),
                diff = disagreement(a),
                active = a === current;
              if (replay && !diff) return null;
              if (!replay && narrow && !active && zoom === 1) return null;
              if (replay && narrow && visible.length > 9 && !active) return null;
              const color = replay ? '#ffbd4c' : CLASS_COLORS[a.aami_label || 'other'];
              return (
                <button
                  key={a.annotation_sample}
                  className={'beat-tag' + (active ? ' is-selected' : '')}
                  style={{ left: 'clamp(11px, ' + x + '%, calc(100% - 11px))', background: color }}
                  aria-label={'选择 ' + a.time_seconds.toFixed(3) + ' 秒心拍 ' + a.aami_label}
                  onPointerDown={(e) => e.stopPropagation()}
                  onClick={() => seek(a.time_seconds)}
                >
                  {replay ? '◆' : a.aami_label}
                </button>
              );
            })}
          {pickedVisible && (
            <div
              className="trace-focus"
              style={{
                left: pickedX + '%',
                color: replay ? '#ffbd4c' : home ? '#145eff' : CLASS_COLORS[picked.aami_label || 'other'],
              }}
            >
              <i style={{ top: sampleY(picked) + '%' }} />
              {(home || replay || hover) && (
                <span className={'beat-note' + (pickedX > 60 ? ' from-end' : '')}>
                  {picked.time_seconds.toFixed(2)} s
                  {replay && disagreement(picked)
                    ? ' · 模型分歧'
                    : home
                      ? ' · ' + picked.aami_label + ' 类'
                      : ''}
                </span>
              )}
            </div>
          )}
          {(player.playing || !pickedVisible || Math.abs(time - picked.time_seconds) > 0.01) && (
            <div ref={line} className="trace-sweep" style={{ left: pct(time) + '%' }} />
          )}
        </div>
        {!home && (
          <div className="trace-axis-x">
            {Array.from({ length: axisSteps + 1 }, (_, i) => (
              <span key={i}>{Number((left + (range * i) / axisSteps).toFixed(2))} s</span>
            ))}
          </div>
        )}
      </div>
      {!home && !replay && (
        <div className="trace-mini">
          <Curve points={points} low={low} high={high} mini />
          <div style={{ left: ((left - start) / duration) * 100 + '%', width: 100 / zoom + '%' }} />
          <input
            aria-label="平移波形窗口"
            type="range"
            min={0}
            max={duration - range}
            step={0.01}
            disabled={zoom === 1}
            value={left - start}
            onChange={(e) => {
              setOffset(Number(e.target.value));
              seek(start + Number(e.target.value) + range / 2);
            }}
          />
        </div>
      )}
      <TransportBar player={player} replay={replay} home={home} toAnalysis={toAnalysis} />
    </>
  );
}

function TransportBar({
  player: p,
  replay,
  home,
  toAnalysis,
}: {
  player: Transport;
  replay: boolean;
  home: boolean;
  toAnalysis: string;
}) {
  const next = p.cues.find((b) => b.time_seconds > p.time + 0.001) ?? p.cues[0];
  return (
    <div className="transport">
      {!home && (
        <button aria-label="上一拍" onClick={() => p.step(-1)} disabled={p.index <= 0}>
          <StepBackwardOutlined aria-hidden="true" />
        </button>
      )}
      <button className="play-key" onClick={p.toggle} aria-label={p.playing ? '暂停回放' : '播放回放'}>
        {p.playing ? <PauseOutlined aria-hidden="true" /> : <CaretRightOutlined aria-hidden="true" />}
      </button>
      {!home && (
        <button aria-label="下一拍" onClick={() => p.step(1)} disabled={p.index >= p.beats.length - 1}>
          <StepForwardOutlined aria-hidden="true" />
        </button>
      )}
      <span className="transport-time">
        {p.time.toFixed(2)} <small>/ {p.end.toFixed(0)} s</small>
      </span>
      <div className="scrubber">
        <input
          type="range"
          aria-label="定位回放时间"
          min={p.start}
          max={p.end}
          step="0.001"
          value={p.time}
          style={{
            background:
              'linear-gradient(to right, #206bff ' +
              ((p.time - p.start) / p.duration) * 100 +
              '%, var(--track) 0)',
          }}
          onChange={(e) => p.seek(Number(e.target.value))}
        />
        {replay &&
          p.cues.map((b) => (
            <button
              aria-label={'跳至分歧 ' + b.time_seconds.toFixed(2) + ' 秒'}
              className="cue"
              aria-pressed={p.current === b}
              key={b.annotation_sample}
              style={{ left: ((b.time_seconds - p.start) / p.duration) * 100 + '%' }}
              onClick={() => p.seek(b.time_seconds)}
            />
          ))}
      </div>
      <select aria-label="回放速度" value={p.speed} onChange={(e) => p.setSpeed(Number(e.target.value))}>
        {[0.5, 1, 1.5, 2].map((v) => (
          <option key={v} value={v}>
            {v}×
          </option>
        ))}
      </select>
      {home && (
        <Link className="trace-link" to={toAnalysis}>
          查看心拍 <ArrowRightOutlined aria-hidden="true" />
        </Link>
      )}
      {replay && (
        <button
          className="studio-btn"
          disabled={!next || (p.cues.length === 1 && p.current === next)}
          onClick={() => p.seek(next.time_seconds)}
        >
          {!next ? '本段无分歧' : p.cues.length === 1 && p.current === next ? '仅此处分歧' : '下一处分歧'}{' '}
          <ForwardOutlined aria-hidden="true" />
        </button>
      )}
    </div>
  );
}
