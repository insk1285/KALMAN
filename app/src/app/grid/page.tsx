import { AutoRefresh } from "@/components/AutoRefresh";
import { EtfCard } from "@/components/EtfCard";
import { GridDesigner } from "@/components/GridDesigner";
import { GridTracker } from "@/components/GridTracker";
import { LadderGrid } from "@/components/LadderGrid";
import { LivePaper } from "@/components/LivePaper";
import { OrderLedger } from "@/components/OrderLedger";
import { RegimeCard } from "@/components/RegimeCard";
import { Card, Disclaimer, Grid, Page, Stat, Status, Tag } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { loadEquity, loadEtf, loadLadder, loadLive, loadRegime } from "@/lib/snapshot";
import { kst, krw, num, price } from "@/lib/format";

export const dynamic = "force-dynamic";
export const metadata = { title: "Grid Manager" };

const REASON: Record<string, string> = { model_admission: "모델 승인 매수", target: "목표가 익절", time: "72h 시간 청산", loss: "손절" };

export default async function GridManager() {
  const [{ snap, market }, live, grid2, grid3, regime, etf, eq2, eq3] = await Promise.all([loadAll(), loadLive(), loadLadder("grid2"), loadLadder("grid3"), loadRegime(), loadEtf(), loadEquity("grid2"), loadEquity("grid3")]);
  const p = snap.protocol;
  const lots = snap.paper.open_lots;
  const fills = snap.paper.recent_fills ?? [];
  const now = Date.now();
  const age = (t: string) => (now - Date.parse(t)) / 3.6e6;
  const overdue = lots.filter((l) => age(l.entry_utc) > p.time_exit_hours);
  const quotes = (market.radar?.coins ?? []).map((c) => ({ coin: c.coin, price: c.price, depth: c.depth1pctKrw }));
  const t = snap.risk.timeout.filter((r) => r.period === "full450");
  const label = (r: string) => snap.rule_labels[r] ?? r;

  return (
    <Page title="Grid Manager" sub="그리드별 매수·보유·매도 상태, 재고와 회수 관리" aside={<AutoRefresh seconds={60} />}>
      <Disclaimer>모의 장부만 표시합니다. 이 앱에는 거래소 주문 기능과 API 키 입력란이 없습니다.</Disclaimer>
      <div className="gt-board">
        <GridTracker name="G2 그리드" g={grid2.data} error={grid2.error} history={eq2} now={now} />
        <GridTracker name="G3 넓은 그리드" g={grid3.data} error={grid3.error} history={eq3} now={now} />
      </div>
      <Grid cols={4}>
        <Stat label="미회수 주문 (모의)" value={`${lots.length}건`} hint={snap.paper.updated_utc ? `엔진 갱신 ${kst(snap.paper.updated_utc)}` : "독립 모의 운용 기록 없음"} />
        <Stat label={`${p.time_exit_hours}h 초과 재고`} value={`${overdue.length}건`} tone={overdue.length ? "down" : ""} />
        <Stat label="그리드 한도" value={`${p.max_units_per_coin} / ${p.max_global_units}단위`} hint="코인별 / 전체" />
        <Stat label="기본 매수 간격" value={`${(p.entry_gap * 100).toFixed(0)}%`} hint={`주문 ${krw(p.notional_krw)} · 확대 ${krw(p.large_notional_krw)}`} />
      </Grid>

      <RegimeCard r={regime.data} error={regime.error} />

      <EtfCard e={etf.data} error={etf.error} now={now} />

      <LadderGrid name="G2 계단식 그리드" g={grid2.data} error={grid2.error} />

      <LadderGrid name="G3 넓은 계단식 그리드" g={grid3.data} error={grid3.error} />

      <LivePaper live={live.data} error={live.error} />

      <Card title="모의 계좌별 주문 상태 (독립 미래 검증)">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>계좌</th><th className="n">현금</th><th className="n">매입원가</th><th className="n">실현손익</th><th className="n">미회수</th><th className="n">체결</th></tr></thead>
            <tbody>
              {snap.paper.accounts.map((a) => (
                <tr key={a.rule}>
                  <td>{label(a.rule)}</td><td className="n">{krw(a.cash_krw)}</td><td className="n">{krw(a.cost_krw)}</td>
                  <td className="n">{krw(a.realized_krw)}</td><td className="n">{a.open_orders}</td><td className="n">{a.fills}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3 style={{ fontSize: 13.5, margin: "16px 0 8px" }}>재고 (주문별 매입가·수량·보유시간)</h3>
        {lots.length ? (
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr><th>계좌</th><th>코인</th><th>상태</th><th>매수</th><th className="n">매입가</th><th className="n">수량</th><th className="n">원가</th><th className="n">손익분기</th><th className="n">목표가</th><th className="n">보유</th><th>사유</th></tr></thead>
              <tbody>
                {lots.map((l, i) => {
                  const h = age(l.entry_utc);
                  return (
                    <tr key={i} className={h > p.time_exit_hours ? "hl" : ""}>
                      <td>{label(l.rule)}</td><td>{l.coin}</td><td><Tag>{l.status ?? "filled"}</Tag></td><td>{kst(l.entry_utc)}</td>
                      <td className="n">{price(l.entry_price)}</td><td className="n">{l.qty}</td><td className="n">{krw(l.cost_krw)}</td>
                      <td className="n">{price((l.entry_price * (1 + p.fee_per_side)) / (1 - p.fee_per_side))}</td>
                      <td className="n">{l.target_price ? price(l.target_price) : "–"}</td>
                      <td className={`n ${h > p.time_exit_hours ? "down" : ""}`}>{num(h, 0)}h</td><td>{l.reason ?? "–"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="empty">미회수 재고 없음 — 독립 미래 검증 시작 ({kst(p.prospective_start_utc)}) 이후 평가 {snap.paper.scored_hours}시간 · 모의 체결 {fills.length}건</p>
        )}
        <h3 style={{ fontSize: 13.5, margin: "16px 0 8px" }}>모의 체결 기록 (최근 {fills.length}건, 사유 포함)</h3>
        {fills.length ? (
          <div className="tbl-wrap scroll-y">
            <table className="tbl">
              <thead><tr><th>시각</th><th>계좌</th><th>코인</th><th>구분</th><th className="n">가격</th><th className="n">단위</th><th className="n">현금 변화</th><th className="n">손익</th><th>사유</th><th className="n">점수</th></tr></thead>
              <tbody>
                {fills.map((f, i) => (
                  <tr key={i}>
                    <td>{kst(f.time)}</td><td>{label(f.rule)}</td><td>{f.coin}</td>
                    <td className={f.side === "buy" ? "" : "up"}>{f.side === "buy" ? "매수" : "매도"}</td>
                    <td className="n">{price(f.price)}</td><td className="n">{f.units}</td>
                    <td className="n">{krw(f.cash_delta)}</td>
                    <td className={`n ${f.side === "sell" ? (f.pnl >= 0 ? "up" : "down") : ""}`}>{f.side === "sell" ? krw(f.pnl) : "–"}</td>
                    <td>{REASON[f.reason] ?? f.reason}</td>
                    <td className="n">{f.prob !== undefined ? `${(f.prob * 100).toFixed(1)}%` : "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="empty">체결 없음 — 모델 점수 {p.score_floor * 100}% 이상 + 급락 조건이 맞을 때만 매수합니다.</p>
        )}
      </Card>

      <Card title="그리드 생성 (설계 시뮬레이터)">
        {quotes.length ? <GridDesigner quotes={quotes} fee={p.fee_per_side} defaultNotional={p.notional_krw} maxUnits={p.max_units_per_coin} /> : <p className="empty">시세 수신 실패</p>}
      </Card>

      <Card title={<>72시간 초과 주문 진단 <Tag>과거 G145</Tag></>}
        note="시간 청산은 보장되지 않습니다: 최소 주문금액 5,000원 미만 잔량과 캔들 거래량 참여 제한(0.01%) 때문에 기한을 넘긴 주문이 생깁니다.">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>전략 (450일)</th><th className="n">매수</th><th className="n">청산 기한 도래</th><th className="n">72h 초과</th><th className="n">초과 후 청산</th><th className="n">기간 말 보유</th><th className="n">초과분 중앙 보유</th><th className="n">최장 보유</th><th className="n">최소금액 미달 시도</th><th className="n">거래량 제한 시도</th></tr></thead>
            <tbody>
              {t.map((r) => (
                <tr key={r.rule as string}>
                  <td>{label(r.rule as string)}</td><td className="n">{r.buys}</td><td className="n">{r.due_orders}</td>
                  <td className="n">{r.over72_orders}</td><td className="n">{r.over72_closed}</td>
                  <td className="n">{(r.over72_still_held as number) > 0 ? <Status level="serious">{String(r.over72_still_held)}</Status> : 0}</td>
                  <td className="n">{r.median_age_over72}h</td><td className="n">{r.max_age_hours}h</td>
                  <td className="n">{r.below_minimum_attempts}</td><td className="n">{r.standalone_volume_attempts}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title={<>주문 이력 — 발생 사유와 적용 전략 <Tag>과거 모의 · 12% 익절 · 450일</Tag></>}
        note="각 주문은 시장 동시 급락 사건 이후 모형 점수 97% 이상에서 2% 그리드로 발생했습니다. 엄격 체결(편도 0.1% 수수료, 가격 교차 0.15%, 참여율 0.01%).">
        <OrderLedger rows={snap.orders.rows} timeExit={p.time_exit_hours} />
      </Card>
    </Page>
  );
}
