"use client";
import { useMemo, useState } from "react";
import { krw, pct, price } from "@/lib/format";

export interface CoinQuote {
  coin: string;
  price: number;
  depth: number | null; // KRW within ±1%
}

// Approximate Upbit KRW tick sizes (current regime; research engine uses its own historical table).
export function tick(p: number) {
  if (p >= 2_000_000) return 1000;
  if (p >= 1_000_000) return 500;
  if (p >= 500_000) return 100;
  if (p >= 100_000) return 50;
  if (p >= 10_000) return 10;
  if (p >= 1_000) return 1;
  if (p >= 100) return 0.1;
  if (p >= 10) return 0.01;
  if (p >= 1) return 0.001;
  return 0.0001;
}
const floorTick = (p: number) => Math.floor(p / tick(p)) * tick(p);
const ceilTick = (p: number) => Math.ceil(p / tick(p)) * tick(p);

export function GridDesigner({ quotes, fee, defaultNotional, maxUnits }: { quotes: CoinQuote[]; fee: number; defaultNotional: number; maxUnits: number }) {
  const [coin, setCoin] = useState(quotes[0]?.coin ?? "BTC");
  const q = quotes.find((x) => x.coin === coin);
  const [gap, setGap] = useState(2);
  const [levels, setLevels] = useState(8);
  const [notional, setNotional] = useState(defaultNotional);
  const [target, setTarget] = useState(12);
  const rows = useMemo(() => {
    if (!q) return [];
    return Array.from({ length: Math.min(levels, maxUnits) }, (_, i) => {
      const buy = floorTick(q.price * (1 - gap / 100) ** (i + 1));
      const qty = notional / buy;
      const cost = notional * (1 + fee);
      const be = ceilTick((buy * (1 + fee)) / (1 - fee));
      const sell = ceilTick(buy * (1 + target / 100));
      const net = sell * qty * (1 - fee) - cost;
      return { i: i + 1, buy, dist: buy / q.price - 1, qty, cost, be, sell, net };
    });
  }, [q, gap, levels, notional, target, fee, maxUnits]);
  const total = rows.reduce((a, r) => a + r.cost, 0);
  const lowest = rows[rows.length - 1]?.buy;
  const impact = q?.depth ? total / q.depth : null;

  return (
    <div>
      <div className="controls">
        <label className="field">코인
          <select value={coin} onChange={(e) => setCoin(e.target.value)}>
            {quotes.map((x) => <option key={x.coin}>{x.coin}</option>)}
          </select>
        </label>
        <label className="field">매수 간격 (%)
          <input type="number" min={0.5} max={20} step={0.5} value={gap} onChange={(e) => setGap(Math.max(0.5, +e.target.value))} />
        </label>
        <label className="field">주문 수 (최대 {maxUnits})
          <input type="number" min={1} max={maxUnits} value={levels} onChange={(e) => setLevels(Math.max(1, Math.min(maxUnits, +e.target.value)))} />
        </label>
        <label className="field">주문금액 (원)
          <input type="number" min={5000} step={1000} value={notional} onChange={(e) => setNotional(Math.max(5000, +e.target.value))} />
        </label>
        <label className="field">목표 익절 (%)
          <input type="number" min={1} max={50} step={1} value={target} onChange={(e) => setTarget(Math.max(1, +e.target.value))} />
        </label>
      </div>
      <p className="muted" style={{ margin: "0 0 10px" }}>
        현재가 ₩{q ? price(q.price) : "–"} · 가격 범위 ₩{lowest ? price(lowest) : "–"} ~ ₩{q ? price(q.price) : "–"} ({pct(lowest && q ? lowest / q.price - 1 : NaN, 1, true)}) ·
        필요 자금 <b>{krw(total)}</b> (수수료 포함) · ±1% 호가 대비 {impact === null ? "–" : pct(impact, 2)}
      </p>
      <div className="tbl-wrap scroll-y">
        <table className="tbl">
          <thead>
            <tr><th>#</th><th className="n">매수가</th><th className="n">현재가 대비</th><th className="n">수량</th><th className="n">매입원가</th><th className="n">손익분기</th><th className="n">목표 매도가</th><th className="n">목표 도달 순손익</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.i}>
                <td>{r.i}</td>
                <td className="n">₩{price(r.buy)}</td>
                <td className="n down">{pct(r.dist, 1)}</td>
                <td className="n">{r.qty.toPrecision(5)}</td>
                <td className="n">{krw(r.cost)}</td>
                <td className="n">₩{price(r.be)}</td>
                <td className="n">₩{price(r.sell)}</td>
                <td className="n up">{krw(r.net)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">설계 도구입니다. 주문을 만들지 않습니다. 틱 크기는 현재 Upbit KRW 규칙을 근사했습니다. 수수료 편도 {pct(fee, 2)}.</p>
    </div>
  );
}
