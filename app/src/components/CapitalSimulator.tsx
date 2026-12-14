"use client";
import { useState } from "react";
import { PERIOD_DAYS, splitVsCash } from "@/lib/capital";
import { krw, pp } from "@/lib/format";
import type { Row } from "@/lib/types";

const CASH = [600_000, 1_000_000, 2_000_000, 7_200_000];
const BUF = [0, 20_000, 60_000, 120_000, 240_000];
const n = (x: unknown) => (typeof x === "number" ? x : NaN);

export function CapitalSimulator({ rows, total, labels }: { rows: Row[]; total: number; labels: Record<string, string> }) {
  const rules = Array.from(new Set(rows.map((r) => r.rule as string)));
  const [rule, setRule] = useState(rules.includes("target120") ? "target120" : rules[0]);
  const [period, setPeriod] = useState("full450");
  const [cash, setCash] = useState(1_000_000);
  const [buf, setBuf] = useState(0);
  const base = rows.find((r) => r.rule === rule && r.period === period && r.scenario === "baseline");
  const required = n(base?.[`path_required_cash_buffer_${buf}`]);
  const diff = cash - required;
  const replay = rows.find((r) => r.rule === rule && r.period === period && r.exchange_cash_krw === cash && r.buffer_per_coin_krw === buf);
  const days = PERIOD_DAYS[period];
  const external = total - cash;

  return (
    <div>
      <div className="controls">
        <label className="field">전략
          <select value={rule} onChange={(e) => setRule(e.target.value)}>{rules.map((r) => <option key={r} value={r}>{labels[r] ?? r}</option>)}</select>
        </label>
        <label className="field">기간
          <select value={period} onChange={(e) => setPeriod(e.target.value)}><option value="full450">과거 450일</option><option value="full180">과거 180일</option></select>
        </label>
        <div className="field">거래 가능 자금 (거래소 배정)
          <div className="seg" role="group" aria-label="거래 가능 자금">
            {CASH.map((c) => <button key={c} aria-pressed={cash === c} onClick={() => setCash(c)}>{c / 1e4}만원</button>)}
          </div>
        </div>
        <div className="field">코인별 임시 예약 버퍼
          <div className="seg" role="group" aria-label="예약 버퍼">
            {BUF.map((b) => <button key={b} aria-pressed={buf === b} onClick={() => setBuf(b)}>{b ? `${b / 1e4}만` : "없음"}</button>)}
          </div>
        </div>
      </div>

      <div className="grid g4" style={{ marginBottom: 12 }}>
        <div className="stat"><span className="stat-l">전체 예산</span><span className="stat-v">{krw(total)}</span><span className="stat-h">수익률 분모</span></div>
        <div className="stat"><span className="stat-l">외부 대기 자금</span><span className="stat-v">{krw(external)}</span><span className="stat-h">거래소 밖</span></div>
        <div className="stat"><span className="stat-l">과거 주문 재현에 필요한 자금</span><span className="stat-v">{krw(required)}</span><span className="stat-h">예약 포함 최대 경로 요구액</span></div>
        <div className="stat"><span className="stat-l">과거 필요 자금 대비 차이</span>
          <span className={`stat-v ${diff >= 0 ? "up" : "down"}`}>{diff >= 0 ? "+" : ""}{krw(diff)}</span>
          <span className="stat-h">{diff >= 0 ? "과거 최대 예약 요구액 충족" : `부족 → 추가 자금 요청 ${krw(-diff)} 또는 주문 거절`}</span>
        </div>
      </div>
      <p className="disclaimer">과거 최대 예약 요구액 기준입니다. 미래 필요 자금은 달라질 수 있습니다.</p>

      <h3 style={{ fontSize: 13.5, margin: "14px 0 8px" }}>이 조합의 과거 재실행 결과 (G153)</h3>
      {replay ? (
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th className="n">순손익</th><th className="n">기준 대비</th><th className="n">총자산 수익률</th><th className="n">거래자금 수익률</th><th className="n">총자산 MDD</th><th className="n">거래자금 MDD</th><th className="n">매수</th><th className="n">현금 부족 거절</th><th className="n">최대 실사용 자본</th><th className="n">최대 예약금</th><th>장부 일치</th></tr></thead>
            <tbody>
              <tr>
                <td className="n">{krw(n(replay.profit_krw))}</td><td className="n">{krw(n(replay.delta_vs_baseline_krw))}</td>
                <td className="n">{pp(n(replay.ret_total_pct))}</td><td className="n">{pp(n(replay.ret_exchange_pct))}</td>
                <td className="n">{pp(n(replay.mdd_total_pct))}</td><td className="n down">{pp(n(replay.mdd_exchange_pct))}</td>
                <td className="n">{String(replay.buys)}</td><td className="n">{String(replay.cash_rejected_candidates)}</td>
                <td className="n">{krw(n(replay.peak_held_cost_krw))}</td><td className="n">{krw(n(replay.peak_reserved_cash_krw))}</td>
                <td>{replay.same_ledger_as_baseline ? "기준과 동일" : "달라짐"}</td>
              </tr>
            </tbody>
          </table>
        </div>
      ) : (
        <p className="muted">이 조합은 직접 재실행하지 않았습니다. 재실행된 조합: 60만/없음, 100만/없음, 200만/6만, 720만/24만. 위 필요 자금 비교만 참고하세요.</p>
      )}
      {replay && (
        <>
          <h3 style={{ fontSize: 13.5, margin: "16px 0 8px" }}>분리 운용 vs 전액 예금 (거래소 {krw(cash)} + 예금 {krw(external)})</h3>
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th className="n">전략 순손익</th><th className="n">거래소 자금 연수익률</th><th className="n">예금 2% 대비</th><th className="n">3% 대비</th><th className="n">4% 대비</th></tr></thead>
              <tbody>
                <tr>
                  <td className="n">{krw(n(replay.profit_krw))}</td>
                  <td className="n">{pp(splitVsCash(n(replay.profit_krw), cash, total, 3, days).exchangeAnnualPct, 1)}</td>
                  {[2, 3, 4].map((k) => { const v = splitVsCash(n(replay.profit_krw), cash, total, k, days).excess; return <td key={k} className={`n ${v < 0 ? "down" : "up"}`}>{krw(v)}</td>; })}
                </tr>
              </tbody>
            </table>
          </div>
          <p className="note">거래소 현금만 이자를 포기한다고 보고 계산합니다. 예금 이자율은 비교용 가정입니다.</p>
        </>
      )}
    </div>
  );
}
