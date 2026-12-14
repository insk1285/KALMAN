// Pure market-radar calculations (no I/O) so they can be unit tested.
// Signals use COMPLETED hourly candles only, matching the research engine convention.

export interface Candle {
  t: string; // candle open time, UTC ISO (no Z)
  o: number;
  h: number;
  l: number;
  c: number;
  v: number; // traded value (KRW)
}

export interface Book {
  bid: number;
  ask: number;
  bidDepthKrw: number; // KRW within 1% of mid
  askDepthKrw: number;
  tick?: number; // smallest price step seen in the book
}

export interface RadarParams {
  crashR24: number; // e.g. -0.05 (log)
  crashR3: number; // e.g. -0.02 (log)
  breadth: number; // e.g. 0.6
  ageHours: number; // e.g. 6
  linkHours: number; // events joined if active hours are within this gap (24)
}

export interface CoinState {
  coin: string;
  price: number;
  lastCompleted: string;
  r3: number;
  r24: number;
  r72: number;
  relR24: number; // vs market median
  crashFlag: boolean;
  rv24: number; // daily realized vol
  volRatio: number; // last 24h value / mean daily value of the prior 7 days
  bounce: number; // close vs 24h low
  recovery: number | null; // 0..1 of the drop retraced since the 72h peak
  turning: boolean; // short-term down-trend easing
  lowAgoHours: number; // hours since 24h low
  missingHours: number; // gaps in the hourly series
  spreadBp: number | null;
  spreadTicks: number | null; // spread in price ticks (1 = tightest possible)
  depth1pctKrw: number | null;
  spark: number[]; // last 72 closes
}

export interface MarketEvent {
  start: string;
  lastActive: string;
  ageHours: number;
  active: boolean; // breadth condition currently met
  linked: boolean; // still within linkHours of last active hour
  pastAgeGate: boolean; // age >= ageHours
}

export interface RadarResult {
  asOf: string; // last completed candle (UTC)
  coins: CoinState[];
  breadthNow: number;
  breadthSeries: { t: string; v: number }[];
  med3: number;
  med24: number;
  btcRel: number;
  medVolRatio: number;
  medBounce: number;
  btcLeads: "btc-first" | "alts-first" | "together" | "n/a";
  event: MarketEvent | null;
  coverage: { expected: number; received: number; missingHours: number };
}

const ln = Math.log;
export const median = (xs: number[]) => {
  const v = xs.filter((x) => Number.isFinite(x)).sort((a, b) => a - b);
  if (!v.length) return NaN;
  const m = Math.floor(v.length / 2);
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
};

const toMs = (t: string) => Date.parse(t.endsWith("Z") ? t : `${t}Z`);
const HOUR = 3_600_000;

function ema(xs: number[], n: number) {
  const k = 2 / (n + 1);
  let e = xs[0];
  for (let i = 1; i < xs.length; i++) e = xs[i] * k + e * (1 - k);
  return e;
}

/** Count missing hourly candles (gaps) in an ascending series. */
export function missingHours(candles: Candle[]): number {
  let miss = 0;
  for (let i = 1; i < candles.length; i++) {
    const gap = Math.round((toMs(candles[i].t) - toMs(candles[i - 1].t)) / HOUR);
    if (gap > 1) miss += gap - 1;
  }
  return miss;
}

/** Forward-fill to a regular hourly grid ending at `end` (inclusive). Missing hours keep the last close. */
export function toGrid(candles: Candle[], end: number, hours: number): (Candle | null)[] {
  const byT = new Map(candles.map((c) => [toMs(c.t), c]));
  const out: (Candle | null)[] = [];
  let last: Candle | null = null;
  for (let i = hours - 1; i >= 0; i--) {
    const t = end - i * HOUR;
    const c = byT.get(t);
    if (c) last = c;
    out.push(c ?? (last ? { ...last, t: new Date(t).toISOString().slice(0, 19), v: 0 } : null));
  }
  return out;
}

export function analyzeCoin(coin: string, candles: Candle[], livePrice: number | null, book: Book | null): CoinState {
  const c = candles.map((x) => x.c);
  const n = c.length;
  const at = (k: number) => c[Math.max(0, n - 1 - k)];
  const r3 = ln(at(0) / at(3));
  const r24 = ln(at(0) / at(24));
  const r72 = ln(at(0) / at(72));
  const rets = c.slice(-25).map((x, i, a) => (i ? ln(x / a[i - 1]) : 0)).slice(1);
  const mu = rets.reduce((a, b) => a + b, 0) / rets.length;
  const rv24 = Math.sqrt(rets.reduce((a, b) => a + (b - mu) ** 2, 0) / Math.max(1, rets.length - 1)) * Math.sqrt(24);
  const value = candles.map((x) => x.v);
  const last24 = value.slice(-24).reduce((a, b) => a + b, 0);
  const prior = value.slice(-24 - 168, -24);
  const priorDaily = prior.length ? (prior.reduce((a, b) => a + b, 0) / prior.length) * 24 : NaN;
  const volRatio = priorDaily > 0 ? last24 / priorDaily : NaN;
  const lows24 = candles.slice(-24);
  let lowIdx = 0;
  lows24.forEach((x, i) => {
    if (x.l < lows24[lowIdx].l) lowIdx = i;
  });
  const low24 = lows24[lowIdx]?.l ?? at(0);
  const bounce = at(0) / low24 - 1;
  // recovery: retrace from the 72h peak (before the low) to the low after it
  const w = candles.slice(-72);
  let peakI = 0;
  w.forEach((x, i) => {
    if (x.h > w[peakI].h) peakI = i;
  });
  let lowI = peakI;
  for (let i = peakI; i < w.length; i++) if (w[i].l < w[lowI].l) lowI = i;
  const drop = w[peakI].h - w[lowI].l;
  const recovery = drop / w[peakI].h > 0.03 && lowI > peakI ? Math.min(1.5, (at(0) - w[lowI].l) / drop) : null;
  const turning = r24 < 0 && r3 > 0 && at(0) > ema(c.slice(-30), 6);
  const mid = book ? (book.bid + book.ask) / 2 : null;
  return {
    coin,
    price: livePrice ?? at(0),
    lastCompleted: candles[n - 1]?.t ?? "",
    r3,
    r24,
    r72,
    relR24: 0,
    crashFlag: false,
    rv24,
    volRatio,
    bounce,
    recovery,
    turning,
    lowAgoHours: lows24.length - 1 - lowIdx,
    missingHours: missingHours(candles),
    spreadBp: book && mid ? ((book.ask - book.bid) / mid) * 1e4 : null,
    spreadTicks: book?.tick ? Math.round((book.ask - book.bid) / book.tick) : null,
    depth1pctKrw: book ? book.bidDepthKrw + book.askDepthKrw : null,
    spark: c.slice(-72),
  };
}

/** Breadth at each hour: share of coins with r24 <= crashR24 or r3 <= crashR3. */
export function breadthSeries(grids: Map<string, (Candle | null)[]>, p: RadarParams) {
  const coins = [...grids.keys()];
  const len = grids.get(coins[0])?.length ?? 0;
  const out: { t: string; v: number; flags: Set<string> }[] = [];
  for (let i = 72; i < len; i++) {
    let hit = 0, valid = 0;
    const flags = new Set<string>();
    let t = "";
    for (const coin of coins) {
      const g = grids.get(coin)!;
      const now = g[i], b3 = g[i - 3], b24 = g[i - 24];
      if (!now || !b3 || !b24) continue;
      t = now.t;
      valid++;
      if (ln(now.c / b24.c) <= p.crashR24 || ln(now.c / b3.c) <= p.crashR3) {
        hit++;
        flags.add(coin);
      }
    }
    if (valid) out.push({ t, v: hit / coins.length, flags });
  }
  return out;
}

/** Most recent crash event from the breadth series (events linked within linkHours). */
export function findEvent(series: { t: string; v: number }[], p: RadarParams): MarketEvent | null {
  let start: string | null = null, lastActive: string | null = null;
  for (const s of series) {
    if (s.v >= p.breadth) {
      if (!lastActive || (toMs(s.t) - toMs(lastActive)) / HOUR > p.linkHours) start = s.t;
      lastActive = s.t;
    }
  }
  if (!start || !lastActive) return null;
  const nowT = series[series.length - 1].t;
  const ageHours = (toMs(nowT) - toMs(start)) / HOUR;
  const sinceActive = (toMs(nowT) - toMs(lastActive)) / HOUR;
  return {
    start,
    lastActive,
    ageHours,
    active: series[series.length - 1].v >= p.breadth,
    linked: sinceActive <= p.linkHours,
    pastAgeGate: ageHours >= p.ageHours,
  };
}

export function buildRadar(
  data: { coin: string; candles: Candle[]; price: number | null; book: Book | null }[],
  p: RadarParams,
): RadarResult {
  const usable = data.filter((d) => d.candles.length > 80);
  const end = Math.max(...usable.map((d) => toMs(d.candles[d.candles.length - 1].t)));
  const hours = Math.max(...usable.map((d) => d.candles.length));
  const grids = new Map(usable.map((d) => [d.coin, toGrid(d.candles, end, hours)]));
  const series = breadthSeries(grids, p);
  // Analyze on the hourly grid so "24h ago" is 24 hours ago even when a coin has gaps
  // (same basis as the breadth flags). Gaps are reported from the raw series.
  const coins = usable.map((d) => {
    const grid = grids.get(d.coin)!.filter((x): x is Candle => x !== null);
    const st = analyzeCoin(d.coin, grid, d.price, d.book);
    const trailing = Math.round((end - toMs(d.candles[d.candles.length - 1].t)) / HOUR);
    st.missingHours = missingHours(d.candles) + trailing;
    return st;
  });
  const med24 = median(coins.map((c) => c.r24));
  const lastFlags = (series[series.length - 1] as { flags?: Set<string> } | undefined)?.flags ?? new Set<string>();
  coins.forEach((c) => {
    c.relR24 = c.r24 - med24;
    c.crashFlag = lastFlags.has(c.coin);
  });
  const btc = coins.find((c) => c.coin === "BTC");
  const alts = coins.filter((c) => c.coin !== "BTC");
  let btcLeads: RadarResult["btcLeads"] = "n/a";
  if (btc && alts.length) {
    const altLow = median(alts.map((a) => a.lowAgoHours));
    const d = btc.lowAgoHours - altLow;
    btcLeads = Math.abs(d) <= 1 ? "together" : d > 0 ? "btc-first" : "alts-first";
  }
  const sliced = series.slice(-120).map(({ t, v }) => ({ t, v }));
  return {
    asOf: new Date(end).toISOString().slice(0, 19),
    coins,
    breadthNow: series.length ? series[series.length - 1].v : NaN,
    breadthSeries: sliced,
    med3: median(coins.map((c) => c.r3)),
    med24,
    btcRel: btc ? btc.r24 - median(alts.map((a) => a.r24)) : NaN,
    medVolRatio: median(coins.map((c) => c.volRatio)),
    medBounce: median(coins.map((c) => c.bounce)),
    btcLeads,
    event: findEvent(series, p),
    coverage: {
      expected: data.length,
      received: usable.length,
      missingHours: coins.reduce((a, c) => a + c.missingHours, 0),
    },
  };
}
