import React, { useEffect, useRef, useState } from 'react';
import { PauseOutlined, CaretRightOutlined } from '@ant-design/icons';
import { useMotionSettings } from '@/utils/motion';

type Point = [number, number, number];
type Surface = (u: number, a: number) => Point;
const TAU = Math.PI * 2;
const { sin, cos, pow, PI } = Math;
const palette = [
  '#1645c82c',
  '#1063fa6b',
  '#0864ffe0',
  '#114adad9',
  '#0636b8e6',
  '#4fc3ffba',
  '#cdffffec',
  '#ffffffeb',
];

// Local coordinates face the viewer. The ventricular apex points down and left
// in the patient's frame (right on screen). Geometry is for illustration only.
function makeHeart() {
  let seed = 27;
  const random = () => (seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296;
  const dots: number[][] = palette.map(() => []);
  function dot([x, y, z]: Point, ink: number, radius = 1) {
    const motion = Math.max(0, Math.min(1, (y + 65) / 90));
    dots[ink].push(x, y, z, radius, motion);
    if (random() < 0.047) {
      const gap = 1 + pow(random(), 3) * 0.55;
      dots[0].push(x * gap, y * gap, z * gap, random() * 1.1 + 0.35, motion);
    }
  }
  function skin(surface: Surface, count: number) {
    for (let i = 0; i < count; i++) {
      const u = random(),
        a = random() * TAU;
      const p = surface(u, a);
      const light = sin(a) * 0.6 - cos(a) * 0.4 + random() * 0.8;
      dot(p, light < -0.15 ? 1 : light < 0.35 ? 3 : light < 1.07 ? 2 : 5, random() * 1.0 + 0.61);
    }
  }
  const wall: Surface = (u, a) => {
    const t = PI * u;
    const radius = pow(Math.max(0, sin(t)), 0.68) * (1.15 - 0.33 * u);
    const ripple = 1 + 0.042 * cos(3 * a + 2 * u) + 0.021 * sin(5 * a - 4 * u);
    const septum = 0.1 * Math.exp(-Math.pow((cos(a) - 0.13 - 0.36 * u) * 9, 2));
    return [
      -18 + 55 * pow(u, 2.4) + 103 * radius * ripple * cos(a),
      -72 + 202 * u - 11 * radius * cos(a),
      8 + 79 * radius * (ripple - septum) * sin(a),
    ];
  };
  skin(wall, 30000);
  // Thin, twisting myocardial fibre bundles.
  for (let j = 0; j < 118; j++) {
    const start = TAU * random(),
      offset = random() * 0.2;
    for (let i = 0; i < 120; i++) {
      const u = offset + (0.79 * i) / 120;
      dot(wall(u, start + u * 0.93 + 0.07 * sin(8 * u + start)), j % 6 === 0 ? 6 : 3, 0.53 + random() * 0.23);
    }
  }
  function atrium(cx: number, cy: number, cz: number, rx: number, ry: number, rz: number) {
    skin(
      (u, a) => [
        cx + rx * sin(u * PI) * cos(a),
        cy + ry * cos(u * PI) + 4 * cos(3 * a) * sin(u * PI),
        cz + rz * sin(u * PI) * sin(a),
      ],
      4100,
    );
  }
  atrium(-69, -46, -14, 43, 45, 45);
  atrium(48, -61, -15, 50, 32, 36);
  // Sweep a circular section along each vessel, including its open cut end.
  function vessel(curve: Point[], radius: number, tip = radius) {
    const along = (u: number): Point => {
      const q = Math.min(0.99999, Math.max(0, u)) * (curve.length - 1);
      const i = Math.floor(q),
        t = q - i;
      const a = curve[Math.max(0, i - 1)],
        b = curve[i],
        c = curve[i + 1],
        d = curve[Math.min(i + 2, curve.length - 1)];
      return b.map(
        (v, k) =>
          v +
          0.5 *
            t *
            (c[k] - a[k] + t * (2 * a[k] - 5 * v + 4 * c[k] - d[k] + t * (-a[k] + 3 * v - 3 * c[k] + d[k]))),
      ) as Point;
    };
    const tube: Surface = (u, a) => {
      const p = along(u),
        l = along(u - 0.003),
        r = along(u + 0.003);
      const [x, y, z] = r.map((n, i) => n - l[i]);
      const len = Math.hypot(x, y, z) || 1,
        xy = Math.hypot(x, y) || 1;
      const size = radius * (1 - u) + tip * u;
      const h = cos(a) * size,
        v = sin(a) * size;
      return [
        p[0] - (y / xy) * h - ((x * z) / (xy * len)) * v,
        p[1] + (x / xy) * h - ((y * z) / (xy * len)) * v,
        p[2] + (xy / len) * v,
      ];
    };
    skin(tube, Math.round(radius * 165));
    for (let j = 0; j < 18; j++)
      for (let i = 0; i <= 70; i++) dot(tube(i / 70, (TAU * j) / 18 + i * 0.005), j % 4 === 0 ? 6 : 3, 0.68);
    for (let i = 0; i < 125; i++) dot(tube(1, (TAU * i) / 125), 6, 1);
  }
  vessel(
    [
      [-74, -44, -10],
      [-74, -79, -9],
      [-70, -113, 2],
    ],
    19,
    14,
  );
  vessel(
    [
      [-22, -29, 0],
      [-33, -82, 2],
      [-12, -111, -5],
      [23, -106, -18],
      [45, -70, -38],
    ],
    23,
    16,
  );
  vessel(
    [
      [-25, -102, -4],
      [-34, -127, 0],
      [-43, -142, 7],
    ],
    12,
    10,
  );
  vessel(
    [
      [-6, -108, -6],
      [-9, -131, -4],
      [-11, -151, 0],
    ],
    9,
    7,
  );
  vessel(
    [
      [15, -106, -9],
      [23, -126, -12],
      [34, -139, -7],
    ],
    11,
    8,
  );
  vessel(
    [
      [-19, -23, 47],
      [7, -59, 40],
      [32, -83, 28],
      [69, -93, 25],
      [100, -78, 54],
    ],
    24,
    16,
  );
  vessel(
    [
      [45, -59, 0],
      [78, -53, 0],
      [99, -39, 28],
    ],
    14,
    10,
  );
  vessel(
    [
      [49, -38, -4],
      [80, -28, -4],
      [94, -19, 20],
    ],
    12,
    8,
  );
  // Branching coronary paths hug the curved ventricular surface.
  function artery(u0: number, u1: number, a0: number, a1: number, width: number, depth: number) {
    const phase = random() * TAU;
    const angle = (v: number) =>
      a0 + (a1 - a0) * v + 0.056 * sin(v * 9 + phase) + 0.017 * sin(v * 21 + phase);
    const count = Math.ceil((Math.abs(u1 - u0) * 210 + Math.abs(a1 - a0) * 72) * 2);
    for (let i = 0; i < count; i++) {
      const v = i / count,
        u = u0 + (u1 - u0) * v,
        a = angle(v);
      const [x, y, z] = wall(u, a);
      const w = width * (1 - 0.6 * v);
      dot([x + 2, y + 1, z + 2], 4, w * 1.6);
      dot([x, y, z + 3], 5, w * 1.4);
      dot([x - 0.5, y - 0.6, z + 4], 7, w * 0.77);
      if (depth > 0 && i % Math.ceil(count / 6) === 0 && v > 0.08 && v < 0.87) {
        const side = (i / Math.ceil(count / 6)) % 2 ? 1 : -1;
        artery(
          u,
          Math.min(0.965, u + (u1 - u0) * 0.34 + 0.045),
          a,
          a + side * (0.24 + random() * 0.42),
          width * 0.53,
          depth - 1,
        );
      }
    }
  }
  artery(0.19, 0.96, 1.35, 1.08, 3.2, 2);
  artery(0.22, 0.4, 1.35, 3.15, 2.5, 2);
  artery(0.2, 0.34, 1.35, 0.02, 2.4, 2);
  artery(0.36, 0.86, 2.65, 1.94, 1.6, 1);
  return dots.map((d) => new Float32Array(d));
}

export default function Heart() {
  const canvas = useRef<HTMLCanvasElement>(null);
  const { reduced, mode } = useMotionSettings();
  const [paused, setPaused] = useState(false);
  const view = useRef({ yaw: 0, pitch: 0 });
  const phase = useRef(0);
  useEffect(() => {
    const el = canvas.current!,
      ctx = el.getContext('2d');
    if (!ctx) return;
    const data = makeHeart();
    let frame = 0,
      last = 0,
      yaw = view.current.yaw,
      pitch = view.current.pitch,
      tx = 0,
      ty = 0,
      visible = true;
    function draw() {
      const time = phase.current;
      const cycle = (time / 960) % 1;
      const beat =
        Math.exp(-Math.pow((cycle - 0.17) / 0.095, 2)) + 0.32 * Math.exp(-Math.pow((cycle - 0.4) / 0.085, 2));
      const a = yaw - 0.16 + 0.14 * sin(time / 2400),
        c = cos(a),
        s = sin(a),
        b = cos(pitch),
        r = sin(pitch);
      const scale = Math.min(el.height / 324, el.width / 276);
      ctx!.clearRect(0, 0, el.width, el.height);
      data.forEach((points, index) => {
        ctx!.fillStyle = palette[index];
        for (let i = 0; i < points.length; i += 5) {
          const squeeze = beat * points[i + 4],
            contraction = 1 - 0.087 * squeeze;
          const x = points[i] * contraction + points[i + 2] * squeeze * 0.058,
            y = points[i + 1] * (1 - 0.065 * squeeze) + 9,
            z = points[i + 2] * contraction;
          const depth = z * c - x * s,
            k = (scale * 670) / (670 - depth);
          const d = points[i + 3] * k * (index === 0 ? 1.15 : index >= 6 ? 0.86 : 1.07);
          ctx!.fillRect(
            el.width / 2 + (x * c + z * s) * k - d / 2,
            el.height / 2 + (y * b - depth * r) * k - d / 2,
            d,
            d,
          );
        }
      });
    }
    function tick(now: number) {
      if (now - last >= 32) {
        phase.current += Math.min(now - last, 50);
        last = now;
        yaw += (tx - yaw) * 0.1;
        pitch += (ty - pitch) * 0.1;
        draw();
      }
      frame = requestAnimationFrame(tick);
    }
    const sync = () => {
      cancelAnimationFrame(frame);
      if (visible && !document.hidden && !reduced && !paused) frame = requestAnimationFrame(tick);
    };
    const observer = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      sync();
    });
    observer.observe(el);
    const resize = new ResizeObserver(() => {
      const ratio = Math.min(window.devicePixelRatio || 1, 1.7);
      el.width = Math.round(el.clientWidth * ratio);
      el.height = Math.round(el.clientHeight * ratio);
      draw();
    });
    resize.observe(el);
    const move = (e: PointerEvent) => {
      const rect = el.getBoundingClientRect();
      tx = ((e.clientX - rect.left - rect.width / 2) / rect.width) * (mode === 'full' ? 1.5 : 1);
      ty = ((e.clientY - rect.top - rect.height / 2) / rect.height) * 0.56;
    };
    const reset = () => {
      tx = ty = 0;
    };
    el.addEventListener('pointermove', move);
    el.addEventListener('pointerleave', reset);
    document.addEventListener('visibilitychange', sync);
    return () => {
      view.current = { yaw, pitch };
      cancelAnimationFrame(frame);
      resize.disconnect();
      observer.disconnect();
      el.removeEventListener('pointermove', move);
      el.removeEventListener('pointerleave', reset);
      document.removeEventListener('visibilitychange', sync);
    };
  }, [paused, reduced, mode]);
  return (
    <div className="heart-scene">
      <svg className="pulse-etch" viewBox="0 0 800 100" preserveAspectRatio="none" aria-hidden="true">
        <defs>
          <path
            id="pulse-unit"
            d="M0 60 H19 Q25 53 30 60 H49 L54 68 60 14 65 78 70 60 H75 Q87 45 99 60 H130"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.6"
          />
        </defs>
        {[0, 130, 260, 390, 520, 650, 780].map((x) => (
          <use key={x} href="#pulse-unit" x={x} />
        ))}
      </svg>
      <canvas ref={canvas} role="img" aria-label="粒子心脏示意动画，非实时信号" />
      {!reduced && (
        <button
          className="pulse-switch"
          onClick={() => setPaused(!paused)}
          aria-label={paused ? '继续心脏动画' : '暂停心脏动画'}
        >
          {paused ? <CaretRightOutlined aria-hidden="true" /> : <PauseOutlined aria-hidden="true" />}心跳动画
        </button>
      )}
    </div>
  );
}
