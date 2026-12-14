import { CapitalSimulator } from "@/components/CapitalSimulator";
import { Card, Grid, Page, Stat, Status } from "@/components/ui";
import { PERIOD_DAYS, splitVsCash } from "@/lib/capital";
import { loadAll } from "@/lib/data";
import { krw, num, pct, pp } from "@/lib/format";
import type { Row } from "@/lib/types";

export const metadata = { title: "Capital Manager" };

const RATE = 3; // reference cash rate for the headline; tables also show 2% and 4%
const SCEN: Record<string, string> = { zero_600k: "60만원", zero_1m: "100만원", buffer60k_2m: "200만원 (예약 버퍼 6만)", baseline: "720만원 전액 (버퍼 24만)" };
const n = (x: unknown) => (typeof x === "number" ? x : NaN);
const tone = (x: number) => (x >= 0 ? "up" : "down");

export default async function Capital() {
  const { snap } = await loadAll();
  const p = snap.protocol;
  const label = (r: string) => snap.rule_labels[r] ?? r;
  const f = snap.capital.funding.filter((r) => r.period === "full450");
  const exchange = snap.paper.exchange_cash_krw ?? 1_000_000;
  const cost = snap.paper.accounts.reduce((a, x) => Math.max(a, x.cost_krw), 0);
  const reserved = snap.paper.open_lots.filter((l) => l.status === "reserved").reduce((a, l) => a + l.cost_krw, 0);
  const days = PERIOD_DAYS.full450;
  const head = snap.capital.buffer.find((r) => r.period === "full450" && r.rule === "target120" && r.scenario === "zero_1m");
  const hs = head ? splitVsCash(n(head.profit_krw), n(head.exchange_cash_krw), p.initial_cash_krw, RATE, days) : null;
  const order = Object.keys(SCEN);
  const replays = snap.capital.buffer
    .filter((r) => SCEN[r.scenario as string])
    .sort((a, b) => (a.period === b.period ? 0 : a.period === "full450" ? -1 : 1) || String(a.rule).localeCompare(String(b.rule)) || order.indexOf(a.scenario as string) - order.indexOf(b.scenario as string));
  const stress = snap.performance.comparison.filter((r) => r.period === "full450" && r.rule === "target120" && ["all", "omit_top1", "omit_top3"].includes(r.scenario as string));
  const STRESS: Record<string, string> = { all: "전체 450일", omit_top1: "최대 1사건 제외", omit_top3: "상위 3사건 제외" };
  return (
    <Page title="Capital Manager" sub="거래소에는 필요한 만큼만, 나머지는 예금 — 분리 운용을 전액 예금과 비교">
      {hs && head && (
        <>
          <Grid cols={4}>
            <Stat label="거래소 배정 자금 (기준안)" value={krw(hs.exchange)} hint={`나머지 ${krw(hs.external)}는 예금 · 과거 최대 실사용 ${krw(n(head.peak_held_cost_krw))}`} />
            <Stat label="거래소 자금 수익률 (12% 익절, 450일)" value={pp(n(head.ret_exchange_pct), 1)} tone={tone(n(head.ret_exchange_pct))} hint={`연 ${pp(hs.exchangeAnnualPct, 1)} · 이자율이 이보다 높아야 예금이 유리`} />
            <Stat label={`분리 운용 − 전액 예금 (연 ${RATE}%)`} value={`${hs.excess >= 0 ? "+" : ""}${krw(hs.excess)}`} tone={tone(hs.excess)} hint={`전략 ${krw(hs.profit)} − 거래소 자금이 못 받은 이자 ${krw(hs.forgone)}`} />
            <Stat label="거래소 자금 기준 최대 손실폭" value={pp(n(head.mdd_exchange_pct), 1)} tone="down" hint={`총자산 기준 ${pp(n(head.mdd_total_pct), 1)}`} />
          </Grid>
          <p className="disclaimer">
            과거 재실행(G153) 결과이며 미래 수익을 보장하지 않습니다. 예금 이자율은 비교용 가정이고 실제 상품이 아닙니다. 수익의 대부분은 소수의 급락 사건에서 나왔습니다(아래 집중도 점검).
          </p>
        </>
      )}

      <Card title="거래소 배정 금액별: 분리 운용 vs 전액 예금 (과거 재실행, G153)"
        note="초과 수익 = 분리 운용 총수익 − 720만원 전액 예금 이자 = 전략 순손익 − 거래소 자금이 받지 못한 이자. 거래소 현금은 이자 0으로 가정. 이자는 연복리.">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr>
              <th>기간</th><th>전략</th><th>거래소 배정</th><th className="n">전략 순손익</th><th className="n">거래소 자금 연수익률</th>
              <th className="n">초과 수익 (예금 2%)</th><th className="n">3%</th><th className="n">4%</th>
              <th className="n">거래소 MDD</th><th>주문 영향</th>
            </tr></thead>
            <tbody>
              {replays.map((r: Row) => {
                const d = PERIOD_DAYS[r.period as string];
                const ex = [2, 3, 4].map((k) => splitVsCash(n(r.profit_krw), n(r.exchange_cash_krw), p.initial_cash_krw, k, d));
                return (
                  <tr key={`${r.period}-${r.rule}-${r.scenario}`}>
                    <td>{r.period === "full450" ? "450일" : "180일"}</td><td>{label(r.rule as string)}</td><td>{SCEN[r.scenario as string]}</td>
                    <td className="n">{krw(n(r.profit_krw))}</td><td className="n">{pp(ex[0].exchangeAnnualPct, 1)}</td>
                    {ex.map((x, i) => <td key={i} className={`n ${tone(x.excess)}`}>{krw(x.excess)}</td>)}
                    <td className="n">{pp(n(r.mdd_exchange_pct), 1)}</td>
                    <td>{r.same_ledger_as_baseline ? <Status level="good">기준과 동일</Status> : <Status level="warning">{`현금 부족 ${num(n(r.cash_blocked_bars))}시간 · 매수 ${num(n(r.buys))}건`}</Status>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title={`수익 집중도 점검 (12% 익절, 거래소 100만원, 예금 ${RATE}%)`}
        note="상위 사건을 빼고 같은 장부를 다시 계산한 결과(G129). 이 경우 최대 실사용 자본이 100만원 아래라 거래소 100만원으로 같은 주문이 체결된다고 가정.">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>표본</th><th className="n">전략 순손익</th><th className="n">거래소 자금 연수익률</th><th className="n">분리 운용 − 전액 예금</th><th className="n">최대 실사용 자본</th></tr></thead>
            <tbody>
              {stress.map((r) => {
                const x = splitVsCash(n(r.profit_krw), 1_000_000, p.initial_cash_krw, RATE, days);
                return (
                  <tr key={r.scenario as string}>
                    <td>{STRESS[r.scenario as string]}</td><td className="n">{krw(n(r.profit_krw))}</td>
                    <td className="n">{pp(x.exchangeAnnualPct, 1)}</td><td className={`n ${tone(x.excess)}`}>{krw(x.excess)}</td>
                    <td className="n">{krw(n(r.peak_cost_krw))}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <h2 style={{ fontSize: 15, margin: "22px 0 10px" }}>현재 모의 계좌</h2>
      <Grid cols={4}>
        <Stat label="주문 예약금 (현재 모의)" value={krw(reserved)} />
        <Stat label="실제 사용 자본" value={krw(cost)} hint={`활용률 ${pct(cost / exchange, 1)} (거래 자금 대비)`} />
        <Stat label="대기 현금" value={krw(p.initial_cash_krw - cost - reserved)} hint={`거래소 ${krw(exchange - cost - reserved)} + 외부 ${krw(p.initial_cash_krw - exchange)}`} />
        <Stat label="최대 동시 매입원가 한도" value={krw(p.max_global_units * p.notional_krw * 1.0)} hint={`${p.max_global_units}단위 × ${krw(p.notional_krw)} (확대 주문 시 증가)`} />
      </Grid>
      <Card title="자금 배분 시뮬레이터 (과거 450/180일)">
        <CapitalSimulator rows={snap.capital.buffer} total={p.initial_cash_krw} labels={snap.rule_labels} />
      </Card>
      <Card title="거래소 현금 수준별 현금 부족으로 막힌 시간봉 (과거 450일, G150)"
        note={`정적 현금 분리 기준. 과거 최소 경로 계산 ${krw(snap.capital.historical_min_cash_krw)}(버퍼 없음)은 미래 자금 권고가 아닙니다.`}>
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>전략</th><th className="n">최대 실사용 자본</th><th className="n">최대 예약 요구(버퍼 포함)</th><th className="n">100만</th><th className="n">200만</th><th className="n">300만</th><th className="n">400만</th><th className="n">500만</th><th className="n">전체 시간봉</th></tr></thead>
            <tbody>
              {f.map((r) => (
                <tr key={r.rule as string}>
                  <td>{label(r.rule as string)}</td>
                  <td className="n">{krw(r.peak_held_cost as number)}</td><td className="n">{krw(r.peak_reserved_cash as number)}</td>
                  {[1, 2, 3, 4, 5].map((m) => <td key={m} className="n">{num(r[`blocked_bars_at_${m}000000`] as number)}</td>)}
                  <td className="n">{num(r.bars as number)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </Page>
  );
}
