import { Card, Disclaimer, Page, Status, Tag } from "@/components/ui";
import { isWideSpread, type Level } from "@/lib/alerts";
import { loadAll } from "@/lib/data";
import { loadBooks } from "@/lib/snapshot";
import { kst, krw, num, pct, pp } from "@/lib/format";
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
  // Limits apply per account: units per coin (max_units_per_coin) and in total (max_global_units).
  const perRule = new Map<string, { total: number; byCoin: Record<string, number> }>();
  for (const l of lots) {
    const a = perRule.get(l.rule) ?? { total: 0, byCoin: {} };
    const u = l.units ?? 1;
    a.total += u;
    a.byCoin[l.coin] = (a.byCoin[l.coin] ?? 0) + u;
    perRule.set(l.rule, a);
  }
  const maxUnits = Math.max(0, ...[...perRule.values()].flatMap((a) => Object.values(a.byCoin)));
  const maxGlobal = Math.max(0, ...[...perRule.values()].map((a) => a.total));
  const books = await loadBooks();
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
    { pri: "P0", name: "전체 동시 투자금 제한", level: maxGlobal <= p.max_global_units ? "good" : "critical", state: `최대 계좌 ${maxGlobal}/${p.max_global_units}단위`, rule: `전체 ${p.max_global_units}단위` },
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
      <ExecutionCheck books={books.data} error={books.error} />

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

const LOT = 144000; // 24-unit coin cap x 6,000 KRW

function ExecutionCheck({ books, error }: { books: Awaited<ReturnType<typeof loadBooks>>["data"]; error?: string }) {
  if (!books)
    return (
      <Card title={<>체결 가정 검증 <Tag>호가 기록</Tag></>}>
        <p className="empty">{error ? `호가 기록 읽기 실패: ${error}` : "아직 호가 기록이 없습니다. 모의 엔진이 매시간 17개 코인 호가를 기록합니다."}</p>
      </Card>
    );
  const a = books.assumptions;
  const rows = Object.entries(books.coins)
    .map(([coin, c]) => ({ coin, c, s: c[`sell_slip_${LOT}`], big: c["sell_slip_1000000"] }))
    .sort((x, y) => (y.s?.median ?? 0) - (x.s?.median ?? 0));
  const worse = rows.filter((r) => (r.s?.median ?? 0) > a.time_exit_slippage_bp);
  const wide = rows.filter((r) => (r.c.over_strict_share ?? 0) > 0.5);
  const level = (bp: number | null | undefined, lim: number): Level => (bp == null ? "warning" : bp > lim * 2 ? "serious" : bp > lim ? "warning" : "good");
  return (
    <Card
      title={<>체결 가정 검증 <Tag>호가 기록 {books.snapshots}회</Tag></>}
      note={`${kst(books.first_utc)} ~ ${kst(books.last_utc)} · 매시간 스냅샷 · 진단 전용(모의 장부에 쓰지 않음)`}
    >
      <p style={{ marginTop: 0 }}>
        모의 엔진 가정: 72h 시간 청산은 시가 대비 <b>{a.time_exit_slippage_bp}bp</b> 불리하게 매도, 매수는 가격이 <b>{a.strict_cross_bp}bp</b> 더 내려가야 체결.
        관측 결과 코인 1개 최대 보유분(₩{num(LOT)})을 즉시 매도할 때 중간가 대비 비용이 가정보다 큰 코인 <b>{worse.length}/{rows.length}개</b>,
        스프레드가 매수 체결 조건({a.strict_cross_bp}bp)보다 넓은 시간이 절반 이상인 코인 <b>{wide.length}개</b>.
      </p>
      <div className="tbl-wrap">
        <table className="tbl">
          <thead><tr>
            <th>코인</th><th className="n">스프레드 중앙</th><th className="n">p90</th><th className="n">{a.strict_cross_bp}bp 초과</th>
            <th className="n">₩{num(LOT)} 매도 비용 (중간가)</th><th className="n">p90</th><th className="n">{a.time_exit_slippage_bp}bp 초과</th>
            <th className="n">호가 깊이 영향 (최우선 매수호가 대비)</th><th className="n">₩100만 매도 불가</th>
          </tr></thead>
          <tbody>
            {rows.map(({ coin, c, s, big }) => (
              <tr key={coin}>
                <td>{coin}</td>
                <td className="n">{num(c.spread_bp.median, 1)}bp</td><td className="n">{num(c.spread_bp.p90, 1)}bp</td>
                <td className="n">{pct(c.over_strict_share ?? 0, 0)}</td>
                <td className="n"><Status level={level(s?.median, a.time_exit_slippage_bp)}>{num(s?.median, 1)}bp</Status></td>
                <td className="n">{num(s?.p90, 1)}bp</td><td className="n">{pct(s?.over_time_exit_share ?? 0, 0)}</td>
                <td className="n">{num(s?.vs_bid_median, 1)}bp</td>
                <td className="n">{big?.too_thin ? `${big.too_thin}회` : "0"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">
        매도 비용(중간가 대비) = 스프레드 절반 + 호가 깊이 영향. 저가 코인은 최소 호가 단위 때문에 스프레드가 구조적으로 넓습니다.
        사건 중(급락 시) 표본이 쌓여야 판단할 수 있으며, 평시 표본만으로 엔진 가정을 바꾸지 않습니다.
      </p>
    </Card>
  );
}
