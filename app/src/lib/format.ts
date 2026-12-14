export const krw = (x: number | null | undefined, d = 0) =>
  x === null || x === undefined || !Number.isFinite(x) ? "–" : `₩${x.toLocaleString("ko-KR", { maximumFractionDigits: d })}`;

export const man = (x: number) => (Math.abs(x) >= 1e4 ? `${(x / 1e4).toLocaleString("ko-KR", { maximumFractionDigits: 1 })}만원` : `${Math.round(x)}원`);

export const pct = (x: number | null | undefined, d = 1, signed = false) =>
  x === null || x === undefined || !Number.isFinite(x) ? "–" : `${signed && x > 0 ? "+" : ""}${(x * 100).toFixed(d)}%`;

/** Value already in percent units. */
export const pp = (x: number | null | undefined, d = 2, signed = true) =>
  x === null || x === undefined || !Number.isFinite(x) ? "–" : `${signed && x > 0 ? "+" : ""}${x.toFixed(d)}%`;

export const num = (x: number | null | undefined, d = 0) =>
  x === null || x === undefined || !Number.isFinite(x) ? "–" : x.toLocaleString("ko-KR", { maximumFractionDigits: d });

export const price = (x: number) =>
  x >= 1000 ? x.toLocaleString("ko-KR", { maximumFractionDigits: 0 }) : x >= 1 ? x.toFixed(2) : x.toPrecision(4);

/** UTC ISO (with or without Z) → "12-14 09:00 KST" */
export const kst = (t: string | null | undefined) => {
  if (!t) return "–";
  const d = new Date(Date.parse(t.endsWith("Z") || t.includes("+") ? t : `${t}Z`) + 9 * 3.6e6);
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getUTCFullYear() % 100}-${p(d.getUTCMonth() + 1)}-${p(d.getUTCDate())} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())} KST`;
};

export const tone = (x: number) => (x > 0 ? "up" : x < 0 ? "down" : "");
