import { Card, Grid, Stat, Tag } from "@/components/ui";
import { kst, krw, num, pp } from "@/lib/format";
import type { GridSummary } from "@/lib/types";

const f = (s: string) => (s === "" || s == null ? NaN : Number(s));

export function LadderGrid({ name, g, error }: { name: string; g: GridSummary | null; error?: string }) {
  if (!g)
    return (
      <Card title={<>{name} <Tag>지정가 · 사전 등록</Tag></>}>
        <p className="empty">{error ? `기록 읽기 실패: ${error}` : "첫 실행 전입니다."}</p>
      </Card>
    );
  const a = g.account;
  const r = g.rules;
  const trips = g.coins.reduce((s, c) => s + c.levels.reduce((t, l) => t + l.round_trips, 0), 0);
  return (
    <Card
      title={<>{name} — {r.coins.length > 6 ? `${r.coins.length}개 코인` : r.coins.join("·")} <Tag>지정가 · 사전 등록</Tag></>}
      note={`시작 ${kst(g.started_utc)} · 마지막 실행 ${kst(g.last_run_utc)} · ${g.runs}회 실행 · 규칙 ${g.rules_digest.slice(0, 12)} · 체결은 완료된 10분봉이 가격을 '넘었을 때'만 인정`}
    >
      <p style={{ marginTop: 0 }}>
        시작 가격 아래 {r.step * 100}% 간격 {r.levels}계단에 ₩{num(r.unit_krw)}씩 지정가 매수를 걸어 두고, 체결된 계단은 한 계단 위에서 팔고 다시 매수를 겁니다. 손절·기준가 이동 없음. 실제 주문은 0건입니다.
      </p>
      <Grid cols={4}>
        <Stat label={`${a.id} 평가금액`} value={krw(a.equity_krw)} tone={a.return_pct > 0 ? "up" : a.return_pct < 0 ? "down" : ""} hint={`${pp(a.return_pct, 2)} · 시작 ${krw(a.initial_krw)}`} />
        <Stat label="현금 / 보유 평가" value={krw(a.cash_krw)} hint={`보유 ${krw(a.positions_krw)}`} />
        <Stat label="실현 손익" value={krw(a.realized_krw)} hint={`왕복 ${trips}회 · 수수료 ${krw(a.fees_krw)}`} />
        <Stat label="체결" value={`매수 ${a.buys} · 매도 ${a.sells}`} hint={a.rejected ? `현금 부족 거절 ${a.rejected}회` : "거절 없음"} />
      </Grid>

      <h3 style={{ fontSize: 13.5, margin: "14px 0 8px" }}>계단 현황 (■ 보유 중 · □ 매수 대기)</h3>
      <div className="tbl-wrap">
        <table className="tbl">
          <thead><tr><th>코인</th><th className="n">기준가</th><th className="n">현재가</th><th className="n">기준 대비</th>
            {Array.from({ length: r.levels }, (_, i) => <th key={i} className="n">{i + 1}단 (−{((i + 1) * r.step * 100).toFixed(0)}%)</th>)}
            <th className="n">보유 원가</th><th className="n">평가</th></tr></thead>
          <tbody>
            {g.coins.map((c) => (
              <tr key={c.coin}>
                <td>{c.coin}</td><td className="n">{num(c.anchor, 2)}</td><td className="n">{num(c.bid, 2)}</td>
                <td className={`n ${c.from_anchor_pct >= 0 ? "up" : "down"}`}>{pp(c.from_anchor_pct, 1)}</td>
                {c.levels.map((l) => (
                  <td key={l.k} className="n" title={l.state === "sell" ? `보유 · 매도 ${num(l.sell, 2)}` : `매수 대기 ${num(l.buy, 2)}`}>
                    {l.state === "sell" ? "■" : "□"} {num(l.buy, 2)}{l.round_trips ? ` ·${l.round_trips}` : ""}
                  </td>
                ))}
                <td className="n">{krw(c.held_cost_krw)}</td><td className={`n ${c.held_value_krw >= c.held_cost_krw ? "up" : "down"}`}>{krw(c.held_value_krw)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h3 style={{ fontSize: 13.5, margin: "14px 0 8px" }}>주문·체결 내역</h3>
      {g.orders.length === 0 ? (
        <p className="empty">아직 체결이 없습니다. 가격이 첫 계단(−{r.step * 100}%)을 뚫고 내려가면 기록됩니다.</p>
      ) : (
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>시각 (KST)</th><th>주문번호</th><th>코인</th><th>구분</th><th className="n">계단</th><th className="n">체결가</th><th className="n">수량</th><th className="n">금액</th><th className="n">수수료</th><th className="n">손익</th><th className="n">주문 후 현금</th></tr></thead>
            <tbody>
              {g.orders.map((o) => (
                <tr key={o.order_id} title={o.note}>
                  <td>{o.time_kst}</td><td>{o.order_id}</td><td>{o.coin}</td>
                  <td className={o.side === "BUY" ? "up" : "down"}>{o.reason === "rejected_cash" ? "매수 거절(현금)" : o.side === "BUY" ? "매수 · 지정가" : "매도 · 지정가"}</td>
                  <td className="n">{o.level}</td><td className="n">{num(f(o.price), 2)}</td><td className="n">{num(f(o.qty), 6)}</td>
                  <td className="n">{krw(f(o.krw))}</td><td className="n">{krw(f(o.fee_krw), 1)}</td>
                  <td className={`n ${f(o.pnl_krw) >= 0 ? "up" : "down"}`}>{Number.isFinite(f(o.pnl_krw)) ? krw(f(o.pnl_krw)) : ""}</td>
                  <td className="n">{krw(f(o.cash_after))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}
