"use client";
import { useMemo, useState } from "react";
import { kst, krw, pct, price } from "@/lib/format";
import type { HistoricalOrder } from "@/lib/types";

type F = "all" | "target" | "time" | "over72";
const LABEL: Record<F, string> = { all: "전체", target: "목표가 청산", time: "시간 청산", over72: "72h 초과" };

export function OrderLedger({ rows, timeExit }: { rows: HistoricalOrder[]; timeExit: number }) {
  const [f, setF] = useState<F>("all");
  const [coin, setCoin] = useState("ALL");
  const coins = useMemo(() => ["ALL", ...Array.from(new Set(rows.map((r) => r.coin))).sort()], [rows]);
  const view = rows.filter((r) => {
    if (coin !== "ALL" && r.coin !== coin) return false;
    if (f === "target") return r.closed && !r.forced;
    if (f === "time") return r.forced;
    if (f === "over72") return (r.hours ?? 0) > timeExit || !r.closed;
    return true;
  });
  const pnl = view.reduce((a, r) => a + r.pnl, 0);
  return (
    <div>
      <div className="controls">
        <div className="seg" role="group" aria-label="청산 유형">
          {(Object.keys(LABEL) as F[]).map((k) => (
            <button key={k} aria-pressed={f === k} onClick={() => setF(k)}>{LABEL[k]}</button>
          ))}
        </div>
        <label className="field">코인
          <select value={coin} onChange={(e) => setCoin(e.target.value)}>{coins.map((c) => <option key={c}>{c}</option>)}</select>
        </label>
        <span className="muted">{view.length}건 · 순손익 합계 {krw(pnl)}</span>
      </div>
      <div className="tbl-wrap scroll-y">
        <table className="tbl">
          <thead>
            <tr><th>코인</th><th>매수 (KST)</th><th>발생 사건</th><th className="n">모형 점수</th><th className="n">매수가</th><th className="n">목표가</th><th>청산</th><th className="n">보유</th><th className="n">순손익</th></tr>
          </thead>
          <tbody>
            {view.map((r, i) => (
              <tr key={i}>
                <td>{r.coin}</td>
                <td>{kst(r.entry).slice(0, 14)}</td>
                <td className="muted">{kst(r.episode).slice(0, 8)} 급락</td>
                <td className="n">{pct(r.prob, 1)}</td>
                <td className="n">{price(r.entry_price)}</td>
                <td className="n">{price(r.target_price)}</td>
                <td>{r.forced ? "시간 청산" : r.closed ? "목표가" : "미청산"}</td>
                <td className={`n ${(r.hours ?? 0) > timeExit ? "down" : ""}`}>{r.hours ?? "–"}h</td>
                <td className={`n ${r.pnl < 0 ? "down" : "up"}`}>{krw(r.pnl)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
