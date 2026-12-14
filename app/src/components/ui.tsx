import type { ReactNode } from "react";
import type { Level } from "@/lib/alerts";

export function Page({ title, sub, children, aside }: { title: string; sub?: string; children: ReactNode; aside?: ReactNode }) {
  return (
    <main className="page">
      <header className="page-head">
        <div>
          <h1>{title}</h1>
          {sub && <p className="sub">{sub}</p>}
        </div>
        {aside}
      </header>
      {children}
    </main>
  );
}

export function Card({ title, note, children, className = "", id }: { title?: ReactNode; note?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section className={`card ${className}`} id={id}>
      {title && <h2>{title}</h2>}
      {children}
      {note && <p className="note">{note}</p>}
    </section>
  );
}

export function Stat({ label, value, hint, tone }: { label: string; value: ReactNode; hint?: ReactNode; tone?: string }) {
  return (
    <div className="stat">
      <span className="stat-l">{label}</span>
      <span className={`stat-v ${tone ?? ""}`}>{value}</span>
      {hint && <span className="stat-h">{hint}</span>}
    </div>
  );
}

const ICON: Record<Level, string> = { critical: "■", serious: "▲", warning: "●", good: "✓" };
const LABEL: Record<Level, string> = { critical: "위험", serious: "주의", warning: "관찰", good: "정상" };

export function Status({ level, children }: { level: Level; children?: ReactNode }) {
  return (
    <span className={`status s-${level}`}>
      <span aria-hidden>{ICON[level]}</span> {children ?? LABEL[level]}
    </span>
  );
}

export function Tag({ children, kind = "" }: { children: ReactNode; kind?: string }) {
  return <span className={`tag ${kind}`}>{children}</span>;
}

export function Grid({ children, cols = 3 }: { children: ReactNode; cols?: number }) {
  return <div className={`grid g${cols}`}>{children}</div>;
}

export function Disclaimer({ children }: { children: ReactNode }) {
  return <p className="disclaimer">{children}</p>;
}

export function Spark({ values, width = 120, height = 28 }: { values: number[]; width?: number; height?: number }) {
  if (values.length < 2) return null;
  const min = Math.min(...values), max = Math.max(...values);
  const y = (v: number) => height - 2 - ((v - min) / (max - min || 1)) * (height - 4);
  const d = values.map((v, i) => `${i ? "L" : "M"}${((i / (values.length - 1)) * width).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const up = values[values.length - 1] >= values[0];
  return (
    <svg width={width} height={height} viewBox={`0 0 ${width} ${height}`} role="img" aria-label="72시간 가격 추이" className="spark">
      <path d={d} fill="none" stroke={up ? "var(--up)" : "var(--down)"} strokeWidth="1.5" strokeLinejoin="round" />
    </svg>
  );
}

export function Meter({ value, threshold, label }: { value: number; threshold: number; label: string }) {
  const v = Math.max(0, Math.min(1, value));
  return (
    <div className="meter" role="meter" aria-valuenow={Math.round(v * 100)} aria-valuemin={0} aria-valuemax={100} aria-label={label}>
      <div className="meter-track">
        <div className={`meter-fill ${value >= threshold ? "hot" : ""}`} style={{ width: `${v * 100}%` }} />
        <div className="meter-th" style={{ left: `${threshold * 100}%` }} title={`기준 ${threshold * 100}%`} />
      </div>
      <div className="meter-axis">
        <span>0%</span>
        <span style={{ left: `${threshold * 100}%` }}>기준 {Math.round(threshold * 100)}%</span>
        <span>100%</span>
      </div>
    </div>
  );
}
