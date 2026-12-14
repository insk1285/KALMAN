import "server-only";
import { buildRadar, type Book, type Candle, type RadarParams, type RadarResult } from "./market-core";

// Upbit public quotation API only (no keys, no orders).
const BASE = "https://api.upbit.com/v1";
const HOUR = 3_600_000;

// In-process cache + rate limiter. Pages render on every request (never stale HTML);
// only real network calls are throttled, so warm renders are instant.
const memo = new Map<string, { at: number; ttl: number; value: Promise<unknown> }>();
let recent: number[] = [];
const MAX_PER_SEC = 8; // Upbit public quotation limit is 10 req/s per IP

async function throttle(): Promise<void> {
  for (;;) {
    const now = Date.now();
    recent = recent.filter((t) => now - t < 1000);
    if (recent.length < MAX_PER_SEC) {
      recent.push(now);
      return;
    }
    await new Promise((r) => setTimeout(r, 1000 - (now - recent[0]) + 5));
  }
}

async function fetchJson<T>(url: string): Promise<T> {
  for (let attempt = 0; ; attempt++) {
    await throttle();
    const res = await fetch(url, {
      headers: { accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(8000),
    });
    if (res.status === 429 && attempt < 3) {
      await new Promise((r) => setTimeout(r, 400 * (attempt + 1)));
      continue;
    }
    if (!res.ok) throw new Error(`${res.status} ${url.replace(BASE, "").split("?")[0]}`);
    return (await res.json()) as T;
  }
}

function getJson<T>(url: string, ttlSec: number): Promise<T> {
  const now = Date.now();
  const hit = memo.get(url);
  if (hit && now - hit.at < hit.ttl) return hit.value as Promise<T>;
  const value = fetchJson<T>(url);
  memo.set(url, { at: now, ttl: ttlSec * 1000, value });
  value.catch(() => memo.delete(url)); // never cache failures
  if (memo.size > 200) for (const [k, v] of memo) if (now - v.at >= v.ttl) memo.delete(k);
  return value;
}

interface UpCandle {
  candle_date_time_utc: string;
  opening_price: number;
  high_price: number;
  low_price: number;
  trade_price: number;
  candle_acc_trade_price: number;
}

/** Completed hourly candles, ascending (up to 199). */
export async function hourlyCandles(coin: string): Promise<Candle[]> {
  // `to` = start of the current hour: Upbit returns only bars that closed before it, so the
  // in-progress bar is excluded and the response for a given hour never changes (cache 1h).
  // A 60s grace after the hour lets Upbit finalize the last bar before it is cached.
  const hourStart = new Date(Math.floor((Date.now() - 60_000) / HOUR) * HOUR).toISOString().slice(0, 19) + "Z";
  const raw = await getJson<UpCandle[]>(
    `${BASE}/candles/minutes/60?market=KRW-${coin}&count=200&to=${encodeURIComponent(hourStart)}`,
    3600,
  );
  return raw
    .map((r) => ({
      t: r.candle_date_time_utc,
      o: r.opening_price,
      h: r.high_price,
      l: r.low_price,
      c: r.trade_price,
      v: r.candle_acc_trade_price,
    }))
    .reverse();
}

interface UpBook {
  market: string;
  orderbook_units: { ask_price: number; bid_price: number; ask_size: number; bid_size: number }[];
}

export async function orderbooks(coins: string[]): Promise<Map<string, Book>> {
  const raw = await getJson<UpBook[]>(`${BASE}/orderbook?markets=${coins.map((c) => `KRW-${c}`).join(",")}`, 20);
  const out = new Map<string, Book>();
  for (const b of raw) {
    const u = b.orderbook_units;
    if (!u?.length) continue;
    const mid = (u[0].ask_price + u[0].bid_price) / 2;
    let bidD = 0, askD = 0;
    for (const x of u) {
      if (x.bid_price >= mid * 0.99) bidD += x.bid_price * x.bid_size;
      if (x.ask_price <= mid * 1.01) askD += x.ask_price * x.ask_size;
    }
    let tick = Infinity;
    for (let i = 1; i < u.length; i++) {
      const d = Math.abs(u[i - 1].bid_price - u[i].bid_price);
      if (d > 0) tick = Math.min(tick, d);
    }
    out.set(b.market.replace("KRW-", ""), {
      bid: u[0].bid_price, ask: u[0].ask_price, bidDepthKrw: bidD, askDepthKrw: askD,
      tick: Number.isFinite(tick) ? tick : undefined,
    });
  }
  return out;
}

export async function tickers(coins: string[]): Promise<Map<string, number>> {
  const raw = await getJson<{ market: string; trade_price: number }[]>(
    `${BASE}/ticker?markets=${coins.map((c) => `KRW-${c}`).join(",")}`,
    15,
  );
  return new Map(raw.map((r) => [r.market.replace("KRW-", ""), r.trade_price]));
}

export interface MarketPayload {
  ok: boolean;
  radar: RadarResult | null;
  errors: string[];
  fetchedUtc: string;
  latencyMs: number;
}

export async function loadMarket(coins: string[], params: RadarParams): Promise<MarketPayload> {
  const t0 = Date.now();
  const errors: string[] = [];
  const candles: { coin: string; candles: Candle[] }[] = [];
  const res = await Promise.allSettled(coins.map((c) => hourlyCandles(c)));
  res.forEach((r, j) => {
    if (r.status === "fulfilled") candles.push({ coin: coins[j], candles: r.value });
    else errors.push(`${coins[j]}: ${String(r.reason).slice(0, 120)}`);
  });
  let books = new Map<string, Book>();
  let prices = new Map<string, number>();
  try {
    [books, prices] = await Promise.all([orderbooks(coins), tickers(coins)]);
  } catch (e) {
    errors.push(`orderbook/ticker: ${String(e).slice(0, 120)}`);
  }
  const usable = candles.filter((c) => c.candles.length > 80);
  const radar = usable.length
    ? buildRadar(
        coins
          .map((coin) => ({
            coin,
            candles: candles.find((c) => c.coin === coin)?.candles ?? [],
            price: prices.get(coin) ?? null,
            book: books.get(coin) ?? null,
          })),
        params,
      )
    : null;
  return { ok: !!radar && errors.length === 0, radar, errors, fetchedUtc: new Date().toISOString(), latencyMs: Date.now() - t0 };
}
