import { GroupedBars } from "@/components/charts";
import { Card, Disclaimer, Page, Tag } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { kst, krw, num, pp } from "@/lib/format";

export const metadata = { title: "Performance" };

export default async function Performance() {
  const { snap } = await loadAll();
  const p = snap.protocol;
  const label = (r: string) => snap.rule_labels[r] ?? r;
  const get = (rule: string, period: string, scenario = "all") =>
    snap.performance.comparison.find((r) => r.rule === rule && r.period === period && r.scenario === scenario);
  const v = (rule: string, period: string, scenario = "all") => (get(rule, period, scenario)?.liq_ret as number) ?? 0;
  const cats = p.rules.map(label);

  return (
    <Page title="Performance" sub="수익성과 전략 비교 — 과거 연구와 미래 독립 모의 운용을 분리">
      <Card title={<>과거 연구 <Tag>탐색적 · 720만원 분모 · 엄격 체결</Tag></>}>
        <GroupedBars label="전략별 과거 순수익률" categories={cats} format="pp1"
          series={[
            { name: "450일 과거 순수익률", values: p.rules.map((r) => v(r, "full450")) },
            { name: "180일 과거 순수익률", values: p.rules.map((r) => v(r, "full180")) },
          ]} />
        <div className="tbl-wrap" style={{ marginTop: 12 }}>
          <table className="tbl">
            <thead>
              <tr>
                <th>전략 (450일)</th><th className="n">순수익률</th><th className="n">순손익</th><th className="n">매수</th><th className="n">회수 사이클</th>
                <th className="n">수수료</th><th className="n">사건 승률</th><th className="n">중앙 보유</th><th className="n">72h 초과</th>
                <th className="n">미회수 재고</th><th className="n">최대 사용 자본</th><th className="n">MDD</th><th className="n">상위 3사건 기여</th>
              </tr>
            </thead>
            <tbody>
              {p.rules.map((r) => {
                const x = get(r, "full450");
                if (!x) return null;
                const fee = snap.performance.fees[`full450:${r}`];
                return (
                  <tr key={r}>
                    <td>{label(r)}</td>
                    <td className="n">{pp(x.liq_ret as number)}</td><td className="n">{krw(x.profit_krw as number)}</td>
                    <td className="n">{num(x.buys as number)}</td><td className="n">{num(x.cycles as number)}</td>
                    <td className="n">{fee !== undefined ? krw(fee) : "–"}</td>
                    <td className="n">{x.positive_episodes}/{x.traded_episodes}</td>
                    <td className="n">{x.median_hours}h</td><td className="n">{x.over72_orders}</td>
                    <td className="n">{krw(x.ending_cost_krw as number)}</td><td className="n">{krw(x.peak_cost_krw as number)}</td>
                    <td className="n down">{pp(x.mdd_pct as number)}</td><td className="n">{pp(x.top3_share_pct as number, 1, false)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="note">수수료는 G146 재실행 기준(해당 규칙만). 미회수 재고 = 기간 말 보유 원가. 승률은 매수가 발생한 급락 사건 중 손익 양수 비율.</p>
      </Card>

      <Card title="급락 사건 기여도 — 상위 사건 제외 재실행 (450일, G140)"
        note={`제외 사건: 상위 1 ${p.historical_omissions.omit_top1?.map((t) => kst(t).slice(0, 8)).join(", ")} · 상위 3 ${p.historical_omissions.omit_top3?.map((t) => kst(t).slice(0, 8)).join(", ")}`}>
        <GroupedBars label="사건 제외 재실행 순수익률" categories={cats} format="pp1"
          series={[
            { name: "전체", values: p.rules.map((r) => v(r, "full450")) },
            { name: "상위 1사건 제외", values: p.rules.map((r) => v(r, "full450", "omit_top1")) },
            { name: "상위 3사건 제외", values: p.rules.map((r) => v(r, "full450", "omit_top3")) },
          ]} />
      </Card>

      <Card title={<>미래 독립 모의 운용 <Tag kind="no">평가 전</Tag></>}>
        <Disclaimer>
          {p.version} 사전 등록 이후 완료 시간봉만 사용합니다. 시작 {kst(p.prospective_start_utc)} · 평가된 시간 {snap.paper.scored_hours}h. 검토 기준({p.minimum_review_criteria.calendar_days}일, 사건 {p.minimum_review_criteria.traded_episodes}개, 청산 주문 {p.minimum_review_criteria.closed_orders}건) 전에는 순위를 결정하지 않습니다.
        </Disclaimer>
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>전략</th><th className="n">현금</th><th className="n">매입원가</th><th className="n">실현손익</th><th className="n">체결</th><th className="n">미회수</th></tr></thead>
            <tbody>
              {snap.paper.accounts.map((a) => (
                <tr key={a.rule}><td>{label(a.rule)}</td><td className="n">{krw(a.cash_krw)}</td><td className="n">{krw(a.cost_krw)}</td><td className="n">{krw(a.realized_krw)}</td><td className="n">{a.fills}</td><td className="n">{a.open_orders}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </Page>
  );
}
