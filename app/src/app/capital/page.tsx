import { CapitalSimulator } from "@/components/CapitalSimulator";
import { Card, Grid, Page, Stat } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { krw, num, pct } from "@/lib/format";

export const metadata = { title: "Capital Manager" };

export default async function Capital() {
  const { snap } = await loadAll();
  const p = snap.protocol;
  const label = (r: string) => snap.rule_labels[r] ?? r;
  const f = snap.capital.funding.filter((r) => r.period === "full450");
  const exchange = snap.paper.exchange_cash_krw ?? 1_000_000;
  const cost = snap.paper.accounts.reduce((a, x) => Math.max(a, x.cost_krw), 0);
  const reserved = snap.paper.open_lots.filter((l) => l.status === "reserved").reduce((a, l) => a + l.cost_krw, 0);
  return (
    <Page title="Capital Manager" sub="자금 배분 및 활용률 — 예약 버퍼 문제를 직접 비교">
      <Grid cols={4}>
        <Stat label="주문 예약금 (현재 모의)" value={krw(reserved)} />
        <Stat label="실제 사용 자본" value={krw(cost)} hint={`활용률 ${pct(cost / exchange, 1)} (거래 자금 대비)`} />
        <Stat label="대기 현금" value={krw(p.initial_cash_krw - cost - reserved)} hint={`거래소 ${krw(exchange - cost - reserved)} + 외부 ${krw(p.initial_cash_krw - exchange)}`} />
        <Stat label="최대 동시 매입원가 한도" value={krw(p.max_global_units * p.notional_krw * 1.0)} hint={`${p.max_global_units}단위 × ${krw(p.notional_krw)} (확대 주문 시 증가)`} />
      </Grid>
      <Card title="자금 배분 시뮬레이터">
        <CapitalSimulator rows={snap.capital.buffer} comparison={snap.performance.comparison} total={p.initial_cash_krw} labels={snap.rule_labels} />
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
