"use client";
import { useState, type ReactNode } from "react";
import { kst, man, pct, pp } from "@/lib/format";

// Formatters are referenced by key because functions cannot cross the server→client boundary.
const FMT = {
  pct0: (v: number) => pct(v, 0),
  pct1: (v: number) => pct(v, 1),
  pp1: (v: number) => pp(v, 1),
  pp2: (v: number) => pp(v, 2),
  man: (v: number) => man(v),
  krw: (v: number) => `${Math.round(v).toLocaleString("ko-KR")}원`,
  num: (v: number) => v.toLocaleString("ko-KR", { maximumFractionDigits: 2 }),
} as const;
const XFMT = { kst: (x: string) => kst(x).slice(3, 14), raw: (x: string) => x } as const;
export type FmtKey = keyof typeof FMT;
export type XFmtKey = keyof typeof XFMT;

// Small dependency-free SVG charts. One y-axis each; series colors from CSS --series-N.

function niceTicks(min: number, max: number, n = 4) {
  const span = max - min || 1;
  const step0 = span / n;
  const mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= step0) ?? step0;
  const lo = Math.floor(min / step) * step, hi = Math.ceil(max / step) * step;
  const out: number[] = [];
  for (let v = lo; v <= hi + step / 2; v += step) out.push(+v.toFixed(10));
  return out;
}

function Tip({ x, y, children, w, h }: { x: number; y: number; children: ReactNode; w: number; h: number }) {
  const left = Math.min(Math.max((x / w) * 100, 12), 88);
  return (
    <div className="tip" style={{ left: `${left}%`, top: `${(Math.max(y, 20) / h) * 100}%` }} role="status">
      {children}
    </div>
  );
}

export interface GroupedBarsProps {
  categories: string[];
  series: { name: string; values: number[] }[];
  format: FmtKey;
  height?: number;
  label: string;
}

export function GroupedBars({ categories, series, format: fk, height = 260, label }: GroupedBarsProps) {
  const format = FMT[fk];
  const [hover, setHover] = useState<{ c: number; s: number } | null>(null);
  const W = 640, H = height, m = { t: 16, r: 8, b: 30, l: 52 };
  const all = series.flatMap((s) => s.values);
  const ticks = niceTicks(Math.min(0, ...all), Math.max(0, ...all));
  const y0 = ticks[0], y1 = ticks[ticks.length - 1];
  const Y = (v: number) => m.t + (1 - (v - y0) / (y1 - y0)) * (H - m.t - m.b);
  const band = (W - m.l - m.r) / categories.length;
  const gap = 2, bw = Math.min(28, (band * 0.7 - gap * (series.length - 1)) / series.length);
  const groupW = bw * series.length + gap * (series.length - 1);
  return (
    <figure className="chart">
      <div className="legend">
        {series.map((s, i) => (
          <span key={s.name}><i style={{ background: `var(--series-${i + 1})` }} />{s.name}</span>
        ))}
      </div>
      <div className="chart-box">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} onMouseLeave={() => setHover(null)}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={m.l} x2={W - m.r} y1={Y(t)} y2={Y(t)} className={t === 0 ? "axis" : "grid"} />
              <text x={m.l - 6} y={Y(t) + 4} textAnchor="end" className="tick">{format(t)}</text>
            </g>
          ))}
          {categories.map((c, ci) => {
            const gx = m.l + band * ci + (band - groupW) / 2;
            return (
              <g key={c}>
                {series.map((s, si) => {
                  const v = s.values[ci];
                  const x = gx + si * (bw + gap);
                  const top = Math.min(Y(v), Y(0)), h = Math.max(1, Math.abs(Y(v) - Y(0)));
                  const r = Math.min(4, bw / 2, h);
                  const pos = v >= 0;
                  const d = pos
                    ? `M${x},${top + h}V${top + r}Q${x},${top} ${x + r},${top}H${x + bw - r}Q${x + bw},${top} ${x + bw},${top + r}V${top + h}Z`
                    : `M${x},${top}V${top + h - r}Q${x},${top + h} ${x + r},${top + h}H${x + bw - r}Q${x + bw},${top + h} ${x + bw},${top + h - r}V${top}Z`;
                  const on = hover && hover.c === ci && hover.s === si;
                  return (
                    <g key={s.name}>
                      <path d={d} fill={`var(--series-${si + 1})`} opacity={hover && !on ? 0.55 : 1} />
                      <rect x={x - gap / 2} y={m.t} width={bw + gap} height={H - m.t - m.b} fill="transparent"
                        onMouseEnter={() => setHover({ c: ci, s: si })} onFocus={() => setHover({ c: ci, s: si })} tabIndex={0}
                        aria-label={`${c} ${s.name} ${format(v)}`} />
                    </g>
                  );
                })}
                <text x={m.l + band * ci + band / 2} y={H - 10} textAnchor="middle" className="tick cat">{c}</text>
              </g>
            );
          })}
        </svg>
        {hover && (
          <Tip w={W} h={H} x={m.l + band * hover.c + band / 2} y={Y(series[hover.s].values[hover.c]) - 8}>
            <b>{categories[hover.c]}</b>
            <span><i style={{ background: `var(--series-${hover.s + 1})` }} />{series[hover.s].name} {format(series[hover.s].values[hover.c])}</span>
          </Tip>
        )}
      </div>
    </figure>
  );
}

export interface LineProps {
  points: { x: string; y: number }[];
  format: FmtKey;
  xFormat?: XFmtKey;
  threshold?: { y: number; label: string };
  yMin?: number;
  yMax?: number;
  height?: number;
  label: string;
}

export function LineChart({ points, format: fk, xFormat: xk = "raw", threshold, yMin, yMax, height = 220, label }: LineProps) {
  const format = FMT[fk], xFormat = XFMT[xk];
  const [hi, setHi] = useState<number | null>(null);
  const W = 520, H = height, m = { t: 14, r: 12, b: 26, l: 44 };
  if (!points.length) return <p className="empty">데이터 없음</p>;
  const ys = points.map((p) => p.y);
  const ticks = niceTicks(yMin ?? Math.min(...ys), yMax ?? Math.max(...ys, threshold?.y ?? -Infinity));
  const y0 = ticks[0], y1 = ticks[ticks.length - 1];
  const X = (i: number) => m.l + (i / Math.max(1, points.length - 1)) * (W - m.l - m.r);
  const Y = (v: number) => m.t + (1 - (v - y0) / (y1 - y0)) * (H - m.t - m.b);
  const d = points.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(p.y).toFixed(1)}`).join("");
  const xt = [0, Math.floor(points.length / 3), Math.floor((2 * points.length) / 3), points.length - 1];
  const onMove = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    setHi(Math.max(0, Math.min(points.length - 1, Math.round(((px - m.l) / (W - m.l - m.r)) * (points.length - 1)))));
  };
  return (
    <figure className="chart">
      <div className="chart-box">
        <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label} onMouseMove={onMove} onMouseLeave={() => setHi(null)}>
          {ticks.map((t) => (
            <g key={t}>
              <line x1={m.l} x2={W - m.r} y1={Y(t)} y2={Y(t)} className="grid" />
              <text x={m.l - 6} y={Y(t) + 4} textAnchor="end" className="tick">{format(t)}</text>
            </g>
          ))}
          {threshold && (
            <g>
              <line x1={m.l} x2={W - m.r} y1={Y(threshold.y)} y2={Y(threshold.y)} className="threshold" />
              <text x={W - m.r} y={Y(threshold.y) - 5} textAnchor="end" className="tick th-label">{threshold.label}</text>
            </g>
          )}
          <path d={d} fill="none" stroke="var(--series-1)" strokeWidth="2" strokeLinejoin="round" />
          {xt.map((i) => (
            <text key={i} x={X(i)} y={H - 8} textAnchor={i === 0 ? "start" : i === points.length - 1 ? "end" : "middle"} className="tick">
              {xFormat(points[i].x)}
            </text>
          ))}
          {hi !== null && (
            <g>
              <line x1={X(hi)} x2={X(hi)} y1={m.t} y2={H - m.b} className="cross" />
              <circle cx={X(hi)} cy={Y(points[hi].y)} r="4.5" fill="var(--series-1)" stroke="var(--surface)" strokeWidth="2" />
            </g>
          )}
        </svg>
        {hi !== null && (
          <Tip w={W} h={H} x={X(hi)} y={Y(points[hi].y) - 10}>
            <b>{xFormat(points[hi].x)}</b>
            <span>{format(points[hi].y)}</span>
          </Tip>
        )}
      </div>
    </figure>
  );
}

/** Horizontal diverging bars (e.g. PnL per crash event). */
export function HBars({ rows, format: fk, label }: { rows: { name: string; value: number; sub?: string }[]; format: FmtKey; label: string }) {
  const format = FMT[fk];
  const [hi, setHi] = useState<number | null>(null);
  const max = Math.max(...rows.map((r) => Math.abs(r.value)), 1);
  const hasNeg = rows.some((r) => r.value < 0);
  return (
    <div className="hbars" role="img" aria-label={label}>
      {rows.map((r, i) => {
        const w = (Math.abs(r.value) / max) * (hasNeg ? 50 : 100);
        return (
          <div key={r.name} className={`hbar ${hi === i ? "on" : ""}`} onMouseEnter={() => setHi(i)} onMouseLeave={() => setHi(null)}>
            <span className="hb-name">{r.name}</span>
            <span className="hb-track">
              <span
                className={`hb-fill ${r.value < 0 ? "neg" : "pos"}`}
                style={hasNeg ? (r.value < 0 ? { right: "50%", width: `${w}%` } : { left: "50%", width: `${w}%` }) : { left: 0, width: `${w}%` }}
              />
              {hasNeg && <span className="hb-zero" />}
            </span>
            <span className="hb-val">{format(r.value)}{r.sub && <small> {r.sub}</small>}</span>
          </div>
        );
      })}
    </div>
  );
}
