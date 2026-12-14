import Link from "next/link";
import { LineChart } from "@/components/charts";
import { Card, Disclaimer, Grid, Meter, Page, Stat, Status, Tag } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { kst, krw, pct, pp } from "@/lib/format";

export const dynamic = "force-dynamic";

export default async function Dashboard() {
  const { snap, market, alerts, gate, source } = await loadAll();
  const p = snap.protocol;
  const radar = market.radar;
  const acct = snap.paper.accounts.find((a) => a.rule === "target120") ?? snap.paper.accounts[0];
  const exchangeCash = snap.paper.exchange_cash_krw ?? 1_000_000;
  const total = p.initial_cash_krw + (acct?.realized_krw ?? 0);
  const openLots = snap.paper.open_lots.filter((l) => l.rule === acct?.rule).length;
  const reserved = snap.paper.open_lots.filter((l) => l.rule === acct?.rule && l.status === "reserved").reduce((a, l) => a + l.cost_krw, 0);
  const cost = acct?.cost_krw ?? 0;
  const comp = snap.performance.comparison.filter((r) => r.scenario === "all");
  const label = (r: string) => snap.rule_labels[r] ?? r;
  const top = alerts.slice(0, 5);

  return (
    <Page
      title="Dashboard"
      sub={`자산 및 시장 종합 현황 · 대표 모의 계좌 ${label(acct?.rule ?? "target120")}`}
      aside={<span className="muted">시장 기준 {kst(radar?.asOf)} 완료봉 · 연구 {source.kind === "drive" ? "Drive" : "저장소"}</span>}
    >
      <Disclaimer>
        모든 금액은 가상 모의 계좌입니다. 실제 거래소 주문 {snap.status.actual_exchange_orders}건. 자금 배분은 화면 예시이며 검증된 미래 운용 규모가 아닙니다.
      </Disclaimer>
      <Grid cols={4}>
        <div className="stat hero">
          <span className="stat-l">총 관리 자산 (가상)</span>
          <span className="stat-v">{krw(total)}</span>
          <span className="stat-h">초기 {krw(p.initial_cash_krw)} · 분모 고정</span>
        </div>
        <Stat label="거래 가능 자금" value={krw(exchangeCash - cost - reserved)} hint="거래소 배정 현금 − 매입원가 − 예약" />
        <Stat label="외부 대기 자금" value={krw(p.initial_cash_krw - exchangeCash)} hint="거래소 밖 현금" />
        <Stat label="예약된 현금" value={krw(reserved)} hint="미체결 매수 주문" />
        <Stat label="실제 매입원가" value={krw(cost)} />
        <Stat label="실현 순손익" value={krw(acct?.realized_krw ?? 0)} tone={(acct?.realized_krw ?? 0) >= 0 ? "" : "down"} hint="수수료 차감" />
        <Stat label="평가손익" value={openLots ? "엔진 값 대기" : krw(0)} hint={`미회수 주문 ${openLots}건`} />
      </Grid>
      <Grid cols={4}>
        <Stat label="감시 대상 코인" value={`${p.coins.length}개`} hint={`수신 ${radar?.coverage.received ?? 0}/${p.coins.length}`} />
        <Stat label="비교 전략" value={`${p.rules.length}개`} hint={`${p.version} 고정 비교군`} />
        <Stat label="미회수 주문" value={`${openLots}건`} hint={`${p.time_exit_hours}h 초과 별도 분류`} />
        <Stat label="독립 검증 경과" value={`${snap.paper.scored_hours}시간`} hint={`검토 기준 ${p.minimum_review_criteria.calendar_days}일 · 사건 ${p.minimum_review_criteria.traded_episodes}개`} />
      </Grid>

      <Grid cols={2}>
        <Card title={<>시장 동시 하락 비율 {radar && <Status level={radar.breadthNow >= p.crash_breadth ? "critical" : radar.breadthNow >= p.crash_breadth / 2 ? "warning" : "good"}>{pct(radar.breadthNow, 0)}</Status>}</>}
          note={<>조건: 24h {pct(p.crash_r24, 0)} 이하 또는 3h {pct(p.crash_r3, 0)} 이하인 코인 비율. <Link href="/radar">Market Radar →</Link></>}>
          {radar ? (
            <>
              <Meter value={radar.breadthNow} threshold={p.crash_breadth} label="현재 동시 하락 비율" />
              <LineChart label="동시 하락 비율 추이" points={radar.breadthSeries.map((s) => ({ x: s.t, y: s.v }))} format="pct0"
                xFormat="kst" threshold={{ y: p.crash_breadth, label: `연구 기준 ${pct(p.crash_breadth, 0)}` }} yMin={0} yMax={1} height={180} />
            </>
          ) : <p className="empty">시장 데이터 수신 실패</p>}
        </Card>
        <Card title="시장 상황 요약">
          {radar ? (
            <dl className="kv">
              <dt>급락 사건</dt>
              <dd>{radar.event?.linked ? <>진행 중 · 시작 {kst(radar.event.start)} · {radar.event.ageHours}시간 경과 {radar.event.pastAgeGate ? <Tag kind="best">연구 매수 구간</Tag> : <Tag>대기 ({p.crash_age_hours}h 미만)</Tag>}</> : "없음"}</dd>
              <dt>3h / 24h 중앙 수익률</dt>
              <dd><span className={radar.med3 < 0 ? "down" : "up"}>{pct(radar.med3, 2, true)}</span> / <span className={radar.med24 < 0 ? "down" : "up"}>{pct(radar.med24, 2, true)}</span></dd>
              <dt>BTC 상대 24h</dt>
              <dd>{pct(radar.btcRel, 2, true)}</dd>
              <dt>거래대금 배수 (중앙)</dt>
              <dd>{radar.medVolRatio.toFixed(2)}×</dd>
              <dt>신규 모의 주문</dt>
              <dd>{gate.open ? <Status level="good">허용 · {gate.reason}</Status> : <Status level="critical">차단 · {gate.reason}</Status>}</dd>
            </dl>
          ) : <p className="empty">–</p>}
          <h3 style={{ fontSize: 13.5, margin: "16px 0 6px" }}>최근 알림</h3>
          {top.map((a) => (
            <div key={a.id} className="alert-row" style={{ gridTemplateColumns: "74px 1fr" }}>
              <Status level={a.level} />
              <span>{a.title}</span>
            </div>
          ))}
          <p className="note"><Link href="/alerts">전체 {alerts.length}건 보기 →</Link></p>
        </Card>
      </Grid>

      <Card title="비교 전략 (과거 탐색 결과, 720만원 분모)" note="과거 450일·180일 결과는 탐색적으로 사용된 데이터입니다. 독립 미래 평가와 구분해서 보세요.">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead>
              <tr><th>전략</th><th className="n">450일</th><th className="n">180일</th><th className="n">상위 3사건 제외 450일</th><th className="n">450일 MDD</th><th>독립 평가</th></tr>
            </thead>
            <tbody>
              {p.rules.map((r) => {
                const g = (period: string, sc = "all") => snap.performance.comparison.find((x) => x.rule === r && x.period === period && x.scenario === sc);
                const a = g("full450"), b = g("full180"), c = g("full450", "omit_top3");
                return (
                  <tr key={r}>
                    <td>{label(r)}</td>
                    <td className="n">{pp(a?.liq_ret as number, 2)}</td>
                    <td className="n">{pp(b?.liq_ret as number, 2)}</td>
                    <td className="n">{pp(c?.liq_ret as number, 2)}</td>
                    <td className="n">{pp(a?.mdd_pct as number, 2)}</td>
                    <td><Tag>미평가 · {snap.paper.scored_hours}h</Tag></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {comp.length === 0 && <p className="empty">결과 없음</p>}
      </Card>
    </Page>
  );
}
