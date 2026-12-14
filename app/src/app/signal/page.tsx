import Link from "next/link";
import { Card, Disclaimer, Grid, Page, Spark, Stat, Status, Tag } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { kst, krw, num, pct, price } from "@/lib/format";

export const metadata = { title: "AI Signal" };

export default async function Signal({ searchParams }: { searchParams: Promise<{ coin?: string }> }) {
  const { snap, market, gate } = await loadAll();
  const p = snap.protocol;
  const q = (await searchParams).coin?.toUpperCase();
  const coin = p.coins.includes(q ?? "") ? q! : "BTC";
  const c = market.radar?.coins.find((x) => x.coin === coin);
  const ev = market.radar?.event;
  const sig = snap.paper.signals?.find((s) => s.coin === coin);
  const ledger = snap.orders.rows.filter((o) => o.coin === coin);
  const closedTarget = ledger.filter((o) => o.closed && !o.forced).length;
  const forced = ledger.filter((o) => o.forced).length;
  const hrs = ledger.map((o) => o.hours ?? 0).sort((a, b) => a - b);
  const medH = hrs.length ? hrs[Math.floor(hrs.length / 2)] : null;
  const pnl = ledger.reduce((a, o) => a + o.pnl, 0);
  const meanProb = ledger.length ? ledger.reduce((a, o) => a + o.prob, 0) / ledger.length : null;
  const ex = snap.market.excursion.find((e) => e.coin === coin);
  const hs = snap.market.horizon_stats;

  const evidence: { ok: boolean | null; t: string; d: string }[] = [
    { ok: !!ev?.linked, t: "시장 환경", d: ev?.linked ? `동시 급락 사건 ${ev.ageHours}시간 경과 (시작 ${kst(ev.start)})` : "동시 급락 사건 없음 — 연구 매수 조건 밖" },
    { ok: c ? c.crashFlag : null, t: "개별 급락", d: c ? `24h ${pct(c.r24, 2, true)} · 3h ${pct(c.r3, 2, true)} · 시장 대비 ${pct(c.relR24, 2, true)}` : "–" },
    { ok: c ? c.turning : null, t: "반등 신호", d: c ? (c.turning ? "3h 상승 전환 + 6h EMA 상회" : `관찰 중 · 24h 저점 이후 ${c.lowAgoHours}시간, 저점 대비 ${pct(c.bounce, 2, true)}`) : "–" },
    { ok: c ? c.rv24 > 0.04 : null, t: "변동성", d: c ? `일 변동성 ${pct(c.rv24, 1)} (${c.rv24 > 0.06 ? "높음" : c.rv24 > 0.03 ? "보통" : "낮음"})` : "–" },
    { ok: c && c.spreadBp !== null ? c.spreadBp < 15 : null, t: "유동성", d: c && c.spreadBp !== null ? `스프레드 ${c.spreadBp.toFixed(1)}bp · ±1% 깊이 ${num((c.depth1pctKrw ?? 0) / 1e6)}백만원` : "호가 없음" },
    { ok: gate.open, t: "데이터 상태", d: gate.reason },
  ];

  return (
    <Page title="AI Signal" sub="주문 후보 분석 — 신호의 근거, 예상 회수시간, 추가 하락 위험, 불확실성">
      <Disclaimer>
        모형 점수는 “7일 내 목표가 도달” 모형의 출력이며, 실제 {pct(0.12, 0)} 수익 달성 확률과 다릅니다. 아래 도달률·회수시간은 과거 모의 주문의 사후 통계입니다.
      </Disclaimer>
      <nav className="controls" aria-label="코인 선택">
        <div className="seg" style={{ flexWrap: "wrap" }}>
          {p.coins.map((x) => (
            <Link key={x} href={`/signal?coin=${x}`} aria-current={x === coin ? "page" : undefined}>{x}</Link>
          ))}
        </div>
      </nav>

      <Grid cols={4}>
        <div className="stat hero">
          <span className="stat-l">{coin} · 7일 목표가 도달 모형 점수</span>
          <span className="stat-v">{sig ? pct(sig.score, 1) : "미연결"}</span>
          <span className="stat-h">
            {sig ? `엔진 산출 ${kst(sig.as_of_utc)} · 기준 ${pct(p.score_floor, 0)} ${sig.score >= p.score_floor ? "충족" : "미달"}` : "연구 엔진이 Drive에 signals를 기록하면 표시됩니다"}
          </span>
        </div>
        <Stat label="현재가" value={c ? `₩${price(c.price)}` : "–"} hint={c ? <Spark values={c.spark} /> : null} />
        <Stat label="주문금액 조건" value={`${krw(p.notional_krw)} / ${krw(p.large_notional_krw)}`} hint={`점수 ${pct(p.large_order_score, 0)} 이상 시 확대`} />
        <Stat label="예상 회수시간 (과거 중앙)" value={medH !== null ? `${medH}시간` : "–"} hint={`${coin} 12% 익절 모의 주문 ${ledger.length}건`} />
        <Stat label="최대 보유 기준" value={`${p.time_exit_hours}시간`} hint={`이후 시간 청산 · 슬리피지 ${pct(p.time_exit_slippage, 2)}`} />
        <Stat label="추가 하락 위험 (과거)" value={ex ? pct(ex.p10_after_low as number, 1) : "–"} hint={ex ? `진입 후 저점 하위 10% · 중앙 ${pct(ex.median_after_low as number, 1)}` : "자료 없음"} tone="down" />
        <Stat label="평균 모형 점수 (과거 주문)" value={meanProb !== null ? pct(meanProb, 1) : "–"} hint={`목표 청산 ${closedTarget} · 시간 청산 ${forced}`} />
      </Grid>

      <Grid cols={2}>
        <Card title="신호 근거">
          <table className="tbl">
            <thead><tr><th>항목</th><th>현재 평가</th><th>상태</th></tr></thead>
            <tbody>
              {evidence.map((e) => (
                <tr key={e.t}>
                  <td>{e.t}</td>
                  <td style={{ whiteSpace: "normal" }}>{e.d}</td>
                  <td>{e.ok === null ? <Tag>–</Tag> : e.ok ? <Status level="good">충족</Status> : <Status level="warning">미충족</Status>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
        <Card title="목표가별 도달 가능성 (과거, 17코인 전체)"
          note={`G133: 급락 사건 매수 ${hs[0]?.n ?? 0}건의 보유시간별 순수익 분포. 미래 시가를 쓴 사후 평가이며 거래 가능 수익이 아닙니다.`}>
          <table className="tbl">
            <thead><tr><th>보유</th><th className="n">평균 순수익</th><th className="n">수익 &gt; 0</th><th className="n">≥ 6%</th><th className="n">≥ 12%</th></tr></thead>
            <tbody>
              {hs.map((h) => (
                <tr key={h.hours as number}>
                  <td>{h.hours}h</td>
                  <td className="n">{pct(h.mean_net as number, 2, true)}</td>
                  <td className="n">{pct(h.positive_share as number, 0)}</td>
                  <td className="n">{pct(h.ge6 as number, 0)}</td>
                  <td className="n">{pct(h.ge12 as number, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {ex && (
            <dl className="kv" style={{ marginTop: 12 }}>
              <dt>{coin} 진입 후 6% 도달</dt><dd>{pct(ex.reached6 as number, 0)} (n={ex.n})</dd>
              <dt>진입가 재하회</dt><dd>{pct(ex.back_to_entry as number, 0)}</dd>
              <dt>72h 종가 중앙</dt><dd>{pct(ex.median_close72 as number, 1, true)}</dd>
            </dl>
          )}
        </Card>
      </Grid>

      <Card title="평가 전략 (사전 등록 비교군)" note={`${p.version} 등록 ${kst(p.registered_utc)} · 결과 확인 후 조건 변경 금지`}>
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>전략</th><th className="n">목표가 (현재가 기준)</th><th className="n">손익분기 (수수료 왕복)</th><th>최대 보유</th></tr></thead>
            <tbody>
              {p.rules.map((r) => {
                const tgt = r.startsWith("target") ? Number(r.slice(6)) / 1000 : null;
                return (
                  <tr key={r}>
                    <td>{snap.rule_labels[r]}</td>
                    <td className="n">{tgt && c ? `₩${price(c.price * (1 + tgt))} (+${pct(tgt, 0)})` : "목표가 없음"}</td>
                    <td className="n">{c ? `₩${price(c.price * (1 + p.fee_per_side) / (1 - p.fee_per_side))}` : "–"}</td>
                    <td>{p.time_exit_hours}h 시간 청산</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="불확실성">
        <ul style={{ margin: 0, paddingLeft: 18, color: "var(--ink-2)" }}>
          <li>과거 수익은 소수 급락 사건에 집중: 12% 전략 상위 3개 사건 기여 약 89%.</li>
          <li>모형 점수는 2% 회수 모델 기반이며 12–20% 목표의 도달 확률로 재해석하지 않습니다.</li>
          <li>최소 주문금액 {krw(5000)}과 거래량 참여 제한으로 72시간 청산이 지연될 수 있습니다.</li>
          <li>독립 미래 검증 {snap.paper.scored_hours}시간 — 검토 기준({p.minimum_review_criteria.calendar_days}일, 사건 {p.minimum_review_criteria.traded_episodes}개, 청산 주문 {p.minimum_review_criteria.closed_orders}건) 미달.</li>
        </ul>
        <p className="note">과거 {coin} 모의 주문 순손익 합계 {krw(pnl)} (12% 익절, 450일).</p>
      </Card>
    </Page>
  );
}
