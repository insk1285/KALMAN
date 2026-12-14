import { Card, Disclaimer, Page, Status, Tag } from "@/components/ui";
import { isWideSpread, type Level } from "@/lib/alerts";
import { loadAll } from "@/lib/data";
import { krw, pct, pp } from "@/lib/format";
import { median } from "@/lib/market-core";

export const dynamic = "force-dynamic";
export const metadata = { title: "Risk Manager" };

function corr(a: number[], b: number[]) {
  const n = Math.min(a.length, b.length);
  const ra = a.slice(-n).map((x, i, s) => (i ? Math.log(x / s[i - 1]) : 0)).slice(1);
  const rb = b.slice(-n).map((x, i, s) => (i ? Math.log(x / s[i - 1]) : 0)).slice(1);
  const ma = ra.reduce((s, x) => s + x, 0) / ra.length, mb = rb.reduce((s, x) => s + x, 0) / rb.length;
  let num = 0, da = 0, db = 0;
  for (let i = 0; i < ra.length; i++) { num += (ra[i] - ma) * (rb[i] - mb); da += (ra[i] - ma) ** 2; db += (rb[i] - mb) ** 2; }
  return num / Math.sqrt(da * db || 1);
}

export default async function Risk() {
  const { snap, market, gate } = await loadAll();
  const p = snap.protocol;
  const r = market.radar;
  const lots = snap.paper.open_lots;
  const unitsBy = lots.reduce<Record<string, number>>((m, l) => ((m[l.coin] = (m[l.coin] ?? 0) + 1), m), {});
  const maxUnits = Math.max(0, ...Object.values(unitsBy));
  const overdue = lots.filter((l) => (Date.now() - Date.parse(l.entry_utc)) / 3.6e6 > p.time_exit_hours).length;
  const coins = r?.coins ?? [];
  const pairs: number[] = [];
  for (let i = 0; i < coins.length; i++) for (let j = i + 1; j < coins.length; j++) pairs.push(corr(coins[i].spark, coins[j].spark));
  const medCorr = median(pairs);
  const thin = coins.filter((c) => isWideSpread(c) || (c.depth1pctKrw ?? Infinity) < 5_000_000);
  const g153 = snap.capital.buffer.find((x) => x.period === "full450" && x.rule === "target120" && x.scenario === "zero_1m");
  const audit = snap.risk.episode_audit;
  const comp = snap.performance.comparison.filter((x) => x.period === "full450" && x.scenario === "all");

  const rows: { pri: "P0" | "P1"; name: string; level: Level; state: string; rule: string }[] = [
    { pri: "P0", name: "코인별 최대 투자금 제한", level: maxUnits <= p.max_units_per_coin ? "good" : "critical", state: `최대 ${maxUnits}/${p.max_units_per_coin}단위`, rule: `코인당 ${p.max_units_per_coin}단위` },
    { pri: "P0", name: "전체 동시 투자금 제한", level: lots.length <= p.max_global_units ? "good" : "critical", state: `${lots.length}/${p.max_global_units}단위`, rule: `전체 ${p.max_global_units}단위` },
    { pri: "P0", name: "거래 가능 자금 기준 손실률", level: "warning", state: `현재 0% · 과거 100만원 배정 시 MDD ${pp(g153?.mdd_exchange_pct as number)}`, rule: "총자산 MDD와 분리 표시" },
    { pri: "P0", name: "최대 보유시간 및 장기 재고", level: overdue ? "serious" : "good", state: `${p.time_exit_hours}h 초과 ${overdue}건`, rule: `${p.time_exit_hours}h 시간 청산, 지연 사유 기록` },
    { pri: "P0", name: "동시 급락 및 상관관계 위험", level: r && r.breadthNow >= p.crash_breadth ? "critical" : medCorr > 0.7 ? "warning" : "good", state: r ? `동시 하락 ${pct(r.breadthNow, 0)} · 72h 수익률 상관 중앙 ${medCorr.toFixed(2)}` : "데이터 없음", rule: "동시 급락 시 코인 분산 효과 감소" },
    { pri: "P0", name: "호가 부족 및 청산 실패 감지", level: thin.length ? "warning" : "good", state: thin.length ? `${thin.map((c) => c.coin).join(", ")} 호가 얇음` : "전 코인 정상", rule: "스프레드 30bp·1틱 초과 또는 ±1% 깊이 500만원 미만" },
    { pri: "P0", name: "데이터 누락 시 신규 주문 차단", level: gate.open ? "good" : "critical", state: gate.open ? `허용 · ${gate.reason}` : `차단 · ${gate.reason}`, rule: "미수신 코인, 완료봉 지연 1.5h 초과 시 차단" },
    { pri: "P0", name: "비상 정지 및 시스템 복구", level: "warning", state: "엔진 연결 전 — 체크포인트·단일 작성자 잠금은 연구 엔진에 구현(G144)", rule: "정지 플래그는 실행 서버 구축 시 연결" },
    { pri: "P1", name: "특정 급락 사건 수익 집중도", level: "serious", state: `12% 전략 상위 3사건 기여 ${pp(comp.find((x) => x.rule === "target120")?.top3_share_pct as number, 1, false)}`, rule: "상위 사건 제외 재실행으로 확인" },
    { pri: "P1", name: "전략별 위험 조정 수익률", level: "good", state: comp.map((x) => `${snap.rule_labels[x.rule as string]} ${((x.liq_ret as number) / Math.abs(x.mdd_pct as number)).toFixed(1)}`).join(" · "), rule: "450일 수익률 ÷ |MDD|" },
  ];

  return (
    <Page title="Risk Manager" sub="손실 및 재고 관리 — 우선순위별 위험 통제 상태">
      <Disclaimer>통제 상태는 모의 장부와 공개 시세 기준입니다. 비상 정지는 실행 서버가 연결되면 동작합니다.</Disclaimer>
      <Card title="위험 통제 항목">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>우선순위</th><th>기능</th><th>상태</th><th>현재 값</th><th>기준</th></tr></thead>
            <tbody>
              {rows.map((x) => (
                <tr key={x.name}>
                  <td><Tag kind={x.pri === "P0" ? "best" : ""}>{x.pri}</Tag></td>
                  <td>{x.name}</td>
                  <td><Status level={x.level} /></td>
                  <td style={{ whiteSpace: "normal" }}>{x.state}</td>
                  <td className="muted" style={{ whiteSpace: "normal" }}>{x.rule}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card title="급락 사건별 수익 집중 (과거 450일, G129)" note="클러스터 부트스트랩: 사건 단위 재표본 시 6% 익절 대비 개선이 양수일 비율.">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>전략</th><th className="n">거래 사건</th><th className="n">수익 사건</th><th className="n">총손익</th><th className="n">상위 3사건</th><th className="n">상위 3 제외</th><th className="n">6% 대비 개선 양수 비율</th></tr></thead>
            <tbody>
              {audit.map((a) => (
                <tr key={a.rule as string}>
                  <td>{snap.rule_labels[a.rule as string] ?? a.rule}</td><td className="n">{a.events}</td><td className="n">{a.positive}</td>
                  <td className="n">{krw(a.total_pnl as number)}</td><td className="n">{krw(a.top3_pnl as number)}</td><td className="n">{krw(a.ex_top3 as number)}</td>
                  <td className="n">{a.rule === "target60" ? "기준" : pct(a.cluster_bootstrap_positive as number, 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </Page>
  );
}
