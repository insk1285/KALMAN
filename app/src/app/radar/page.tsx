import { AutoRefresh } from "@/components/AutoRefresh";
import { LineChart } from "@/components/charts";
import { Card, Disclaimer, Grid, Meter, Page, Spark, Stat, Status, Tag } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { kst, num, pct } from "@/lib/format";

export const dynamic = "force-dynamic";
export const metadata = { title: "Market Radar" };

const LEAD = { "btc-first": "BTC 저점 선행", "alts-first": "알트 저점 선행", together: "동시", "n/a": "–" } as const;

export default async function Radar() {
  const { snap, market } = await loadAll();
  const p = snap.protocol;
  const r = market.radar;
  if (!r) {
    return (
      <Page title="Market Radar" sub="급락 및 반등 감지">
        <Card title="시장 데이터 수신 실패">{market.errors.map((e) => <p key={e} className="muted">{e}</p>)}</Card>
      </Page>
    );
  }
  const coins = [...r.coins].sort((a, b) => a.r24 - b.r24);
  const hist = snap.market.forecast;
  return (
    <Page title="Market Radar" sub="시장 환경과 반등 가능성 — Upbit 공개 시간봉 (완료봉 기준)" aside={<AutoRefresh seconds={60} />}>
      <Disclaimer>
        실시간 시장 상태(위)와 연구용 기준(동시 하락 {pct(p.crash_breadth, 0)} · 사건 후 {p.crash_age_hours}시간)을 함께 표시합니다. 연구 기준 충족은 매수 지시가 아닙니다.
      </Disclaimer>
      <Grid cols={4}>
        <Stat label="시장 동시 하락 비율" value={pct(r.breadthNow, 0)} hint={`연구 기준 ${pct(p.crash_breadth, 0)}`} tone={r.breadthNow >= p.crash_breadth ? "down" : ""} />
        <Stat label="급락 지속시간" value={r.event?.linked ? `${r.event.ageHours}시간` : "사건 없음"} hint={r.event ? `${r.event.linked ? "시작" : "직전 사건 시작"} ${kst(r.event.start)}` : "최근 약 5일 내 없음"} />
        <Stat label="BTC 주도 여부" value={LEAD[r.btcLeads]} hint={`BTC 24h 상대 ${pct(r.btcRel, 2, true)}`} />
        <Stat label="거래량 (24h/7일 평균)" value={`${r.medVolRatio.toFixed(2)}×`} hint="감시 코인 중앙값" />
      </Grid>

      <Grid cols={2}>
        <Card title="연구 기준 대비 현재 상태">
          <Meter value={r.breadthNow} threshold={p.crash_breadth} label="동시 하락 비율" />
          <div style={{ marginTop: 10 }}>
            {[
              { on: r.breadthNow >= p.crash_breadth, t: `동시 하락 ${pct(p.crash_breadth, 0)} 이상`, d: `현재 ${pct(r.breadthNow, 0)}` },
              { on: !!r.event?.linked, t: "급락 사건 연결 (활성 간격 24h 이내)", d: r.event ? `마지막 활성 ${kst(r.event.lastActive)}` : "없음" },
              { on: !!r.event?.linked && r.event.pastAgeGate, t: `사건 시작 후 ${p.crash_age_hours}시간 경과`, d: r.event?.linked ? `${r.event.ageHours}시간` : "진행 중 사건 없음" },
              { on: false, t: `주문 점수 ${p.score_floor * 100}% 이상 (연구 엔진)`, d: snap.paper.signals?.length ? `${snap.paper.signals.length}개 후보` : "엔진 점수 미연결" },
            ].map((s) => (
              <div className="step" key={s.t}>
                <span className={`dot ${s.on ? "on" : ""}`} aria-hidden />
                <div><b>{s.t}</b> <span className="muted">· {s.d}</span> {s.on ? <Tag kind="ok">충족</Tag> : <Tag>미충족</Tag>}</div>
              </div>
            ))}
          </div>
        </Card>
        <Card title="동시 하락 비율 추이 (최근 시간봉)">
          <LineChart label="동시 하락 비율" points={r.breadthSeries.map((s) => ({ x: s.t, y: s.v }))} format="pct0"
            xFormat="kst" threshold={{ y: p.crash_breadth, label: `기준 ${pct(p.crash_breadth, 0)}` }} yMin={0} yMax={1} />
        </Card>
      </Grid>

      <Card title={<>코인별 분석 <span className="muted" style={{ fontWeight: 400 }}>24h 수익률 낮은 순 · 기준 {kst(r.asOf)} 완료봉</span></>}
        note="급락 = 24h ≤ −5% 또는 3h ≤ −2% (로그수익률). 회복 진행률 = 72h 고점 이후 하락폭 중 되돌린 비율(하락폭 3% 미만이면 –). 상승 전환 = 24h 하락 중 3h 상승 + 6시간 EMA 상회. 스프레드·깊이는 현재 공개 호가.">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead>
              <tr>
                <th>코인</th><th>72h</th><th className="n">3h</th><th className="n">24h</th><th className="n">72h</th><th className="n">시장 대비</th>
                <th className="n">변동성(일)</th><th className="n">거래량 배수</th><th className="n">저점 대비</th><th className="n">회복 진행률</th>
                <th>상태</th><th className="n">스프레드</th><th className="n">±1% 깊이</th>
              </tr>
            </thead>
            <tbody>
              {coins.map((c) => (
                <tr key={c.coin} className={c.crashFlag ? "hl" : ""}>
                  <td><b>{c.coin}</b></td>
                  <td><Spark values={c.spark} width={90} height={22} /></td>
                  <td className={`n ${c.r3 < 0 ? "down" : "up"}`}>{pct(c.r3, 2, true)}</td>
                  <td className={`n ${c.r24 < 0 ? "down" : "up"}`}>{pct(c.r24, 2, true)}</td>
                  <td className={`n ${c.r72 < 0 ? "down" : "up"}`}>{pct(c.r72, 2, true)}</td>
                  <td className="n">{pct(c.relR24, 2, true)}</td>
                  <td className="n">{pct(c.rv24, 1)}</td>
                  <td className="n">{Number.isFinite(c.volRatio) ? `${c.volRatio.toFixed(2)}×` : "–"}</td>
                  <td className="n">{pct(c.bounce, 2, true)}</td>
                  <td className="n">{c.recovery === null ? "–" : pct(c.recovery, 0)}</td>
                  <td>
                    {c.crashFlag && <Status level="critical">급락</Status>} {c.turning && <Tag kind="ok">상승 전환</Tag>}
                    {!c.crashFlag && !c.turning && <span className="muted">–</span>}
                  </td>
                  <td className="n">{c.spreadBp === null ? "–" : `${c.spreadBp.toFixed(1)}bp`}{c.spreadTicks !== null && <span className="muted"> ·{c.spreadTicks}틱</span>}</td>
                  <td className="n">{c.depth1pctKrw === null ? "–" : `${num(c.depth1pctKrw / 1e6, 0)}백만`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="과거 급락 사건의 6시간 시점 상태와 이후 시장 반응 (연구 데이터)"
        note="G97 사건 예측 자료. 시장 중앙값 기준 사후 수익률이며 실제 거래 가능 수익이 아닙니다. 현재 값과 비교용.">
        <div className="tbl-wrap scroll-y">
          <table className="tbl">
            <thead><tr><th>사건 시작</th><th>구분</th><th className="n">동시 하락</th><th className="n">3h 중앙</th><th className="n">24h 중앙</th><th className="n">BTC 상대</th><th className="n">거래량 배수</th><th className="n">이후 24h</th><th className="n">이후 72h</th></tr></thead>
            <tbody>
              <tr className="hl">
                <td><b>현재</b></td><td>실시간</td><td className="n">{pct(r.breadthNow, 0)}</td><td className="n">{pct(r.med3, 2, true)}</td><td className="n">{pct(r.med24, 2, true)}</td>
                <td className="n">{pct(r.btcRel, 2, true)}</td><td className="n">{r.medVolRatio.toFixed(2)}×</td><td className="n">?</td><td className="n">?</td>
              </tr>
              {hist.map((h) => (
                <tr key={h.episode as string}>
                  <td>{kst(h.episode as string)}</td><td>{h.split === "train" ? "학습" : "평가"}</td>
                  <td className="n">{pct(h.breadth as number, 0)}</td><td className="n">{pct(h.med3 as number, 2, true)}</td><td className="n">{pct(h.med24 as number, 2, true)}</td>
                  <td className="n">{pct(h.btc_rel as number, 2, true)}</td><td className="n">{(h.volratio as number).toFixed(2)}×</td>
                  <td className={`n ${(h.r24 as number) < 0 ? "down" : "up"}`}>{pct(h.r24 as number, 2, true)}</td>
                  <td className={`n ${(h.r72 as number) < 0 ? "down" : "up"}`}>{pct(h.r72 as number, 2, true)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </Page>
  );
}
