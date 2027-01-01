import { useCallback, useEffect, useRef, useState } from "react";

// The brand animates in at 1 s and is fully formed at about 1.9 s. It then
// holds for over a second before the exit fade. All canvas motion (camera,
// bars, line chart) finishes by 3 s, so the exit starts only after it settles.
const BRAND_DELAY_MS = 1000;
const LEAVE_DELAY_MS = 3200;
// Matches the 700 ms fade-out in .login-intro.is-leaving.
const INTRO_DURATION_MS = 3950;

type Vec3 = { x: number; y: number; z: number };
type Stage = "idle" | "named" | "leaving";

const CYAN = "53, 220, 255";
const GOLD = "240, 207, 140";
const BLUE = "71, 125, 255";
const EDGE = "143, 230, 247";
const WEB = "43, 143, 208";
const BAR_HEIGHTS = [1.2, 2, 1.7, 3, 3.6, 4.8];
const CHART_POINTS: Array<[number, number]> = [
  [0, 0],
  [1.2, 0.9],
  [2.4, 0.5],
  [3.6, 2.1],
  [4.8, 1.9],
  [6, 3.8],
];
const CHART_SAMPLES = 100;

function ease(value: number): number {
  const t = Math.min(1, Math.max(0, value));
  return t * t * (3 - 2 * t);
}

function buildNetwork() {
  let seed = 20260412;
  const rand = () => {
    seed = (seed * 16807) % 2147483647;
    return (seed - 1) / 2147483646;
  };
  const points: Vec3[] = Array.from({ length: 70 }, () => ({
    x: (rand() - 0.5) * 30,
    y: (rand() - 0.5) * 17,
    z: (rand() - 0.5) * 8,
  }));
  const links: Array<[number, number]> = [];
  for (let i = 0; i < points.length; i += 1) {
    for (let j = i + 1; j < points.length; j += 1) {
      const a = points[i];
      const b = points[j];
      const dx = a.x - b.x;
      const dy = a.y - b.y;
      const dz = a.z - b.z;
      if (Math.sqrt(dx * dx + dy * dy + dz * dz) < 5.5) links.push([i, j]);
    }
  }
  const pulses = links
    .filter((_, index) => index % 5 === 0)
    .map((link) => ({ link, offset: rand() }));
  return { points, links, pulses };
}

/** Catmull-Rom sample of the trend line, u from 0 to 1. */
function chartPoint(u: number): [number, number] {
  const last = CHART_POINTS.length - 1;
  const scaled = Math.min(0.999999, Math.max(0, u)) * last;
  const index = Math.floor(scaled);
  const t = scaled - index;
  const p0 = CHART_POINTS[Math.max(0, index - 1)];
  const p1 = CHART_POINTS[index];
  const p2 = CHART_POINTS[Math.min(last, index + 1)];
  const p3 = CHART_POINTS[Math.min(last, index + 2)];
  const catmull = (a: number, b: number, c: number, d: number) =>
    0.5 *
    (2 * b +
      (-a + c) * t +
      (2 * a - 5 * b + 4 * c - d) * t * t +
      (-a + 3 * b - 3 * c + d) * t * t * t);
  return [
    catmull(p0[0], p1[0], p2[0], p3[0]),
    catmull(p0[1], p1[1], p2[1], p3[1]),
  ];
}

const NETWORK = buildNetwork();

function drawScene(
  canvas: HTMLCanvasElement,
  elapsed: number,
  width: number,
  height: number
) {
  const ctx = canvas.getContext("2d");
  if (!ctx) return;
  const { points, links, pulses } = NETWORK;
  const t = elapsed;
  const aspect = width / height;
  const camZ = 26 - 6 * ease(t / 3);
  const focal = height / 2 / Math.tan((50 * Math.PI) / 360);

  const project = (x: number, y: number, z: number) => {
    const depth = Math.max(1, camZ - z);
    return {
      x: width / 2 + (x * focal) / depth,
      y: height / 2 - (y * focal) / depth,
      depth,
    };
  };

  ctx.clearRect(0, 0, width, height);
  ctx.globalCompositeOperation = "lighter";

  // Rotating 3D data network.
  const netScale = Math.min(1, Math.max(0.45, aspect * 1.15));
  const angle = Math.sin(t * 0.2) * 0.18;
  const cos = Math.cos(angle);
  const sin = Math.sin(angle);
  const rotated: Vec3[] = points.map((p) => ({
    x: (p.x * cos - p.z * sin) * netScale,
    y: p.y * netScale,
    z: (p.x * sin + p.z * cos) * netScale,
  }));
  const projected = rotated.map((p) => project(p.x, p.y, p.z));

  const reveal = ease(t / 2);
  const visibleLinks = Math.floor(links.length * reveal);
  ctx.lineWidth = 1;
  ctx.strokeStyle = `rgba(${WEB}, 0.35)`;
  ctx.beginPath();
  for (let i = 0; i < visibleLinks; i += 1) {
    const [a, b] = links[i];
    ctx.moveTo(projected[a].x, projected[a].y);
    ctx.lineTo(projected[b].x, projected[b].y);
  }
  ctx.stroke();

  // Glowing nodes: cyan, with every seventh node in gold.
  for (const goldPass of [false, true]) {
    const color = goldPass ? GOLD : CYAN;
    for (const halo of [true, false]) {
      ctx.fillStyle = `rgba(${color}, ${halo ? 0.16 : 0.95})`;
      ctx.beginPath();
      rotated.forEach((_, index) => {
        if ((index % 7 === 0) !== goldPass) return;
        const p = projected[index];
        const core = Math.max(1.2, (0.09 * focal) / p.depth);
        const radius = halo ? core * 3.2 : core;
        ctx.moveTo(p.x + radius, p.y);
        ctx.arc(p.x, p.y, radius, 0, Math.PI * 2);
      });
      ctx.fill();
    }
  }

  // Light pulses that travel along the links.
  for (const pulse of pulses) {
    const [a, b] = pulse.link;
    const travel = (t * 0.5 + pulse.offset) % 1;
    const x = rotated[a].x + (rotated[b].x - rotated[a].x) * travel;
    const y = rotated[a].y + (rotated[b].y - rotated[a].y) * travel;
    const z = rotated[a].z + (rotated[b].z - rotated[a].z) * travel;
    const p = project(x, y, z);
    const core = Math.max(1.4, (0.1 * focal) / p.depth);
    ctx.fillStyle = `rgba(255, 255, 255, 0.16)`;
    ctx.beginPath();
    ctx.arc(p.x, p.y, core * 3.4, 0, Math.PI * 2);
    ctx.fill();
    ctx.fillStyle = `rgba(255, 255, 255, 0.95)`;
    ctx.beginPath();
    ctx.arc(p.x, p.y, core, 0, Math.PI * 2);
    ctx.fill();
  }

  ctx.globalCompositeOperation = "source-over";

  // Bar graph, bottom left.
  const scale = Math.min(1, aspect);
  const half = 9.3 * aspect;
  const barsX = -half + 0.8;
  const barsY = -7.5;
  BAR_HEIGHTS.forEach((maxHeight, index) => {
    const grow = ease((t - 0.3 - index * 0.15) / 1);
    const barHeight = Math.max(0.01, maxHeight * grow * scale);
    const localX = index * 0.9;
    const corners = [
      { x: barsX + (localX - 0.3) * scale, y: barsY, z: -0.3 * scale },
      { x: barsX + (localX + 0.3) * scale, y: barsY, z: -0.3 * scale },
      { x: barsX + (localX + 0.3) * scale, y: barsY + barHeight, z: -0.3 * scale },
      { x: barsX + (localX - 0.3) * scale, y: barsY + barHeight, z: -0.3 * scale },
      { x: barsX + (localX - 0.3) * scale, y: barsY, z: 0.3 * scale },
      { x: barsX + (localX + 0.3) * scale, y: barsY, z: 0.3 * scale },
      { x: barsX + (localX + 0.3) * scale, y: barsY + barHeight, z: 0.3 * scale },
      { x: barsX + (localX - 0.3) * scale, y: barsY + barHeight, z: 0.3 * scale },
    ].map((corner) => project(corner.x, corner.y, corner.z));

    const fillFace = (indices: number[]) => {
      ctx.fillStyle = `rgba(${BLUE}, 0.16)`;
      ctx.beginPath();
      indices.forEach((cornerIndex, position) => {
        const p = corners[cornerIndex];
        if (position === 0) ctx.moveTo(p.x, p.y);
        else ctx.lineTo(p.x, p.y);
      });
      ctx.closePath();
      ctx.fill();
    };
    fillFace([0, 1, 2, 3]);
    fillFace([3, 2, 6, 7]);
    fillFace([1, 5, 6, 2]);

    const edges: Array<[number, number]> = [
      [0, 1], [1, 5], [5, 4], [4, 0],
      [3, 2], [2, 6], [6, 7], [7, 3],
      [0, 3], [1, 2], [5, 6], [4, 7],
    ];
    ctx.strokeStyle = `rgba(${EDGE}, 0.8)`;
    ctx.lineWidth = 1;
    ctx.beginPath();
    for (const [from, to] of edges) {
      ctx.moveTo(corners[from].x, corners[from].y);
      ctx.lineTo(corners[to].x, corners[to].y);
    }
    ctx.stroke();
  });

  // Line graph, top right.
  const chartScale = Math.min(1, aspect);
  const chartX = half - 7 * chartScale;
  const chartY = 3.5;
  const chartAt = (x: number, y: number) =>
    project(chartX + x * chartScale, chartY + y * chartScale, 0);

  ctx.strokeStyle = `rgba(${EDGE}, 0.5)`;
  ctx.lineWidth = 1;
  ctx.beginPath();
  let axisPoint = chartAt(0, 4);
  ctx.moveTo(axisPoint.x, axisPoint.y);
  axisPoint = chartAt(0, -0.3);
  ctx.lineTo(axisPoint.x, axisPoint.y);
  axisPoint = chartAt(6.2, -0.3);
  ctx.lineTo(axisPoint.x, axisPoint.y);
  ctx.stroke();

  const chartProgress = ease((t - 0.5) / 2);
  if (chartProgress > 0) {
    ctx.strokeStyle = `rgba(${GOLD}, 0.95)`;
    ctx.lineWidth = Math.max(2, 3 * chartScale);
    ctx.lineJoin = "round";
    ctx.lineCap = "round";
    ctx.beginPath();
    const samples = Math.max(1, Math.floor(CHART_SAMPLES * chartProgress));
    for (let i = 0; i <= samples; i += 1) {
      const [x, y] = chartPoint(i / CHART_SAMPLES);
      const p = chartAt(x, y);
      if (i === 0) ctx.moveTo(p.x, p.y);
      else ctx.lineTo(p.x, p.y);
    }
    ctx.stroke();
  }
}

interface LoginIntroProps {
  onDone: () => void;
}

/**
 * Cinematic intro shown before the sign-in form on every visit. It uses a local
 * canvas animation, so it needs no network access and fits the app
 * Content-Security-Policy. "Skip intro" reveals the form at once.
 */
export function LoginIntro({ onDone }: LoginIntroProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const timers = useRef<number[]>([]);
  const [stage, setStage] = useState<Stage>("idle");

  const skip = useCallback(() => {
    timers.current.forEach((timer) => window.clearTimeout(timer));
    timers.current = [];
    onDone();
  }, [onDone]);

  useEffect(() => {
    timers.current.push(
      window.setTimeout(() => setStage("named"), BRAND_DELAY_MS),
      window.setTimeout(() => setStage("leaving"), LEAVE_DELAY_MS),
      window.setTimeout(onDone, INTRO_DURATION_MS)
    );
    return () => {
      timers.current.forEach((timer) => window.clearTimeout(timer));
      timers.current = [];
    };
  }, [onDone]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || typeof window.requestAnimationFrame !== "function") return;
    if (!canvas.getContext("2d")) return;

    const reduced =
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    let width = window.innerWidth;
    let height = window.innerHeight;
    const start = performance.now();

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = window.innerWidth;
      height = window.innerHeight;
      canvas.width = Math.max(1, Math.floor(width * dpr));
      canvas.height = Math.max(1, Math.floor(height * dpr));
      const ctx = canvas.getContext("2d");
      if (ctx) ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const render = (now: number) => {
      const elapsed = reduced ? 10 : (now - start) / 1000;
      drawScene(canvas, elapsed, width, height);
      if (!reduced) frame = window.requestAnimationFrame(render);
    };

    resize();
    window.addEventListener("resize", resize);
    frame = window.requestAnimationFrame(render);
    return () => {
      window.removeEventListener("resize", resize);
      window.cancelAnimationFrame(frame);
    };
  }, []);

  return (
    <div
      className={`login-intro ${stage === "idle" ? "" : `is-${stage}`}`}
      role="presentation"
    >
      <canvas ref={canvasRef} className="login-intro-canvas" aria-hidden="true" />
      <div className="login-intro-brand" aria-hidden="true">
        VENTUREX
      </div>
      <p className="sr-only">VentureX intro. The sign-in form opens in a moment.</p>
      {stage !== "leaving" && (
        <button type="button" className="login-intro-skip" onClick={skip}>
          Skip intro
        </button>
      )}
    </div>
  );
}
