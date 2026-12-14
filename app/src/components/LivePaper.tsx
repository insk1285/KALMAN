import { Card, Grid, Stat, Tag } from "@/components/ui";
import { kst, krw, num, pp } from "@/lib/format";
import type { LiveSummary } from "@/lib/types";

const REASON: Record<string, string> = {
  entry: "급락 진입", grid_add: "그리드 추가 매수", take_profit: "목표가 익절", time_exit: "72h 시간 청산",
  rejected_cash: "현금 부족 거절", time_exit_skipped: "호가 부족 매도 보류",
};
const ACCT: Record<string, string> = { "G1-T8": "8% 익절 / 72h", "G1-H72": "72h 보유" };
const STATUS: Record<string, string> = { trigger: "진입 신호", quiet: "조용", market_not_calm: "시장 전체 하락(제외)", collapse_excluded: "폭락(제외)", no_data: "데이터 없음" };
const f = (s: string) => (s === "" || s == null ? NaN : Number(s));

export function LivePaper({ live, error }: { live: LiveSummary | null; error?: string }) {
  if (!live)
    return (
      <Card title={<>G1 실전형 모의 <Tag>실제 호가 체결</Tag></>}>
        <p className="empty">{error ? `실전형 모의 기록 읽기 실패: ${error}` : "첫 실행 전입니다. 30분마다 실제 호가로 주문을 모의 체결해 기록합니다."}</p>
      </Card>
    );
  const r = live.rules;
  const watch = [...live.last_signals].filter((s) => s.r24_pct != null).sort((a, b) => (a.r24_pct ?? 0) - (b.r24_pct ?? 0)).slice(0, 5);
  return (
    <Card
      title={<>G1 실전형 모의 — 개별 코인 급락 그리드 <Tag>실제 호가 체결 · 사전 등록</Tag></>}
      note={`시작 ${kst(live.started_utc)} · 마지막 실행 ${kst(live.last_run_utc)} · ${live.runs}회 실행 · 급락 사건 ${live.episodes_total}건 · 규칙 ${live.rules_digest.slice(0, 12)}`}
    >
      <p style={{ marginTop: 0 }}>
        한 코인만 24시간 {pp((Math.exp(r.trigger_r24_max) - 1) * 100, 0)} 이상 급락하고 시장은 조용할 때, 실제 매도호가를 따라 시장가로 ₩{num(r.unit_krw)}씩 매수
        ({r.grid_step * 100}% 더 내려갈 때마다 추가, 최대 {r.max_units_per_episode}회). 수수료 {r.fee * 100}%, 스프레드 {r.max_spread_bp}bp 초과·유의 종목 제외. 실제 주문은 0건입니다.
      </p>
      <Grid cols={4}>
        {live.accounts.map((a) => (
          <Stat key={a.id} label={`${a.id} · ${ACCT[a.id] ?? ""}`} value={krw(a.equity_krw)} tone={a.return_pct > 0 ? "up" : a.return_pct < 0 ? "down" : ""}
            hint={`${pp(a.return_pct, 2)} · 현금 ${krw(a.cash_krw)} · 보유 ${a.open_lots}건 · 실현 ${krw(a.realized_krw)} · 수수료 ${krw(a.fees_krw)}`} />
        ))}
        <Stat label="진행 중 급락 사건" value={`${Object.keys(live.active_episodes).length}건`}
          hint={Object.entries(live.active_episodes).map(([c, e]) => `${c} ${e.units}회 매수`).join(" · ") || "없음"} />
        <Stat label="가장 많이 떨어진 코인 (24h)" value={watch[0] ? `${watch[0].coin} ${pp(watch[0].r24_pct, 1)}` : "–"}
          hint={watch.slice(1).map((s) => `${s.coin} ${pp(s.r24_pct, 1)}`).join(" · ")} />
      </Grid>

      {live.open_lots.length > 0 && (
        <>
          <h3 style={{ fontSize: 13.5, margin: "14px 0 8px" }}>보유 중</h3>
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th>계좌</th><th>코인</th><th>매수 시각</th><th className="n">매수가</th><th className="n">수량</th><th className="n">원가</th><th className="n">현재 매수호가</th><th className="n">평가손익</th><th className="n">지정가 매도</th></tr></thead>
              <tbody>
                {live.open_lots.map((l) => (
                  <tr key={l.lot_id}>
                    <td>{l.account}</td><td>{l.coin}</td><td>{kst(l.entry_utc)}</td><td className="n">{num(l.price, 4)}</td>
                    <td className="n">{num(l.qty, 6)}</td><td className="n">{krw(l.cost_krw)}</td><td className="n">{num(l.bid, 4)}</td>
                    <td className={`n ${l.unrealized_krw >= 0 ? "up" : "down"}`}>{krw(l.unrealized_krw)}</td><td className="n">{l.target ? num(l.target, 4) : "72h 후 시장가"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <h3 style={{ fontSize: 13.5, margin: "14px 0 8px" }}>주문·체결 내역</h3>
      {live.orders.length === 0 ? (
        <p className="empty">아직 체결이 없습니다. 조건에 맞는 급락이 오면 여기에 기록됩니다.</p>
      ) : (
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>시각 (KST)</th><th>주문번호</th><th>계좌</th><th>코인</th><th>구분</th><th>사유</th><th className="n">체결가</th><th className="n">수량</th><th className="n">금액</th><th className="n">수수료</th><th className="n">중간가 대비</th><th className="n">손익</th><th className="n">주문 후 현금</th></tr></thead>
            <tbody>
              {live.orders.map((o) => (
                <tr key={o.order_id}>
                  <td>{o.time_kst}</td><td>{o.order_id}</td><td>{o.account}</td><td>{o.coin}</td>
                  <td className={o.side === "BUY" ? "up" : "down"}>{o.side === "BUY" ? "매수" : "매도"} · {o.type === "MARKET" ? "시장가" : "지정가"}</td>
                  <td title={o.note}>{REASON[o.reason] ?? o.reason}</td>
                  <td className="n">{num(f(o.price), 4)}</td><td className="n">{num(f(o.qty), 6)}</td><td className="n">{krw(f(o.krw))}</td>
                  <td className="n">{krw(f(o.fee_krw), 1)}</td><td className="n">{Number.isFinite(f(o.slip_bp)) ? `${num(f(o.slip_bp), 1)}bp` : "–"}</td>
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
