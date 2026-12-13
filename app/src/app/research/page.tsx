import { HBars } from "@/components/charts";
import { Card, Grid, Page, Stat, Status, Tag } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { kst, krw, pp } from "@/lib/format";

export const metadata = { title: "Research Lab" };

const CAPS: { name: string; desc: string; state: string; level: "good" | "warning" | "serious" }[] = [
  { name: "Backtest Engine", desc: "과거 데이터 기반 대량 실험", state: "구축", level: "good" },
  { name: "Strategy Builder", desc: "매수·매도·보유 조건 조합", state: "연구 코드에서 구성 (앱 UI 미구축)", level: "warning" },
  { name: "Strategy Comparison", desc: "동일 조건 전략별 성과 비교", state: "구축 (G137 고정 비교군)", level: "good" },
  { name: "Parameter Matrix", desc: "여러 변수 동시 배치 검증", state: "구축 (G131 기간×규칙)", level: "good" },
  { name: "Walk-forward Test", desc: "시간순 학습 및 평가", state: "사전 등록 완료 · 미래 평가 대기", level: "warning" },
  { name: "Event Analysis", desc: "급락 사건별 수익 및 손실", state: "구축 (G129/G154)", level: "good" },
  { name: "Paper Trading", desc: "독립 미래 모의 검증", state: "1차 구축 · 상시 실행 서버 미구축", level: "warning" },
  { name: "Model Registry", desc: "모델 버전·학습 데이터 관리", state: "프로토콜 JSON + SHA-256", level: "good" },
  { name: "GitHub 연동", desc: "연구 코드, PR, CI, 결과 기록", state: "insk1285/KALMAN · Actions", level: "good" },
  { name: "Research Handoff", desc: "주요 발견 및 다음 연구", state: "HANDOFF.md / TASK_REGISTRY.md", level: "good" },
];

export default async function Research() {
  const { snap } = await loadAll();
  const p = snap.protocol;
  const label = (r: string) => snap.rule_labels[r] ?? r;
  const periods = ["full450", "full180", "expanded180", "pretrain121", "julaug62"];
  const PL: Record<string, string> = { full450: "17코인 450일", full180: "17코인 180일", expanded180: "42코인 180일", pretrain121: "학습 전 121일", julaug62: "7–8월 62일" };
  const rules = Array.from(new Set(snap.performance.g131.map((r) => r.rule as string)));
  const cell = (rule: string, period: string) => snap.performance.g131.find((r) => r.rule === rule && r.period === period);
  const best450 = snap.performance.g131.filter((r) => r.period === "full450").sort((a, b) => (b.liq_ret as number) - (a.liq_ret as number))[0];
  const maxAbs = Math.max(...snap.performance.g131.map((r) => Math.abs(r.liq_ret as number)));
  const ep = snap.risk.episode_pnl.filter((r) => r.period === "full450" && r.rule === "target120");
  const mrc = p.minimum_review_criteria;
  const start = Date.parse(p.prospective_start_utc);
  const days = Math.max(0, (Date.now() - start) / 864e5);
  const repo = `https://github.com/${snap.source.repo}`;

  return (
    <Page title="Research Lab" sub="전략 개발 및 검증 — 과거 탐색 결과와 독립 평가를 분리">
      <Grid cols={2}>
        <Card title="백테스트 최고 전략 (과거 탐색)">
          <p style={{ fontSize: 20, margin: "0 0 4px" }}><b>{label(best450?.rule as string)}</b> <Tag kind="best">450일 최고</Tag></p>
          <p className="muted" style={{ margin: 0 }}>{pp(best450?.liq_ret as number)} · {krw(best450?.profit as number)} · MDD {pp(best450?.mdd as number)}</p>
          <p className="note">최근 180일과 42코인 확장에서는 고정 익절이 우세. 탐색에 사용된 데이터이므로 승인된 전략이 아닙니다.</p>
        </Card>
        <Card title="독립 평가 통과 전략">
          <p style={{ fontSize: 20, margin: "0 0 4px" }}><b>없음</b> <Tag kind="no">평가 전</Tag></p>
          <p className="muted" style={{ margin: 0 }}>{p.version} 등록 {kst(p.registered_utc)} · 미래 평가 시작 {kst(p.prospective_start_utc)}</p>
          <div style={{ marginTop: 10 }} className="grid g3">
            <Stat label="경과 일수" value={`${days.toFixed(1)} / ${mrc.calendar_days}일`} />
            <Stat label="평가된 시간봉" value={`${snap.paper.scored_hours}h`} />
            <Stat label="필요 사건 / 청산" value={`${mrc.traded_episodes} / ${mrc.closed_orders}`} />
          </div>
          <p className="note">검토 기준은 사전에 정한 최소 조건이며 통계적 증명이 아닙니다.</p>
        </Card>
      </Grid>

      <Card title="Parameter Matrix — 청산 규칙 × 평가 구간 (G131, 720만원 분모 순수익률)"
        note="색이 짙을수록 높은 수익률. 각 행은 같은 2% 매수 그리드·주문 모형·엄격 체결 조건입니다.">
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>규칙</th>{periods.map((x) => <th key={x} className="n">{PL[x]}</th>)}</tr></thead>
            <tbody>
              {rules.map((r) => (
                <tr key={r}>
                  <td>{label(r)}</td>
                  {periods.map((x) => {
                    const c = cell(r, x);
                    const v = c?.liq_ret as number | undefined;
                    const a = v === undefined ? 0 : Math.max(0, v) / maxAbs;
                    return (
                      <td key={x} className="n" title={c ? `매수 ${c.buys} · MDD ${pp(c.mdd as number)} · 시간청산 ${c.forced}` : "미실행"}
                        style={{ background: v === undefined ? undefined : `color-mix(in srgb, var(--series-1) ${Math.round(a * 55)}%, transparent)` }}>
                        {v === undefined ? <span className="muted">–</span> : pp(v)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Grid cols={2}>
        <Card title="Event Analysis — 사건별 손익 (12% 익절, 450일, G154)" note="양수 파랑·음수 주황. 소수 사건이 전체 수익 대부분을 차지합니다.">
          <HBars label="사건별 손익" format="krw" rows={ep.map((e) => ({ name: kst(e.episode as string).slice(0, 8), value: e.pnl_krw as number }))} />
        </Card>
        <Card title="기능 현황">
          <table className="tbl">
            <tbody>
              {CAPS.map((c) => (
                <tr key={c.name}><td><b>{c.name}</b><br /><span className="muted">{c.desc}</span></td><td style={{ whiteSpace: "normal" }}><Status level={c.level}>{c.state}</Status></td></tr>
              ))}
            </tbody>
          </table>
        </Card>
      </Grid>

      <Grid cols={2}>
        <Card title="Model Registry" note={`엔진 ${snap.engine.file} · SHA-256 ${snap.engine.engine_sha256.slice(0, 12)}… · 모델 ${snap.engine.model_sha256.slice(0, 12)}…`}>
          <div className="tbl-wrap scroll-y" style={{ maxHeight: 300 }}>
            <table className="tbl">
              <thead><tr><th>파일</th><th>버전</th><th className="n">학습 표본</th></tr></thead>
              <tbody>
                {snap.models.map((m) => (
                  <tr key={m.file} className={m.file.includes("g137") ? "hl" : ""}>
                    <td><a href={`${repo}/blob/main/research/kalman_crypto/models/${m.file}`} target="_blank" rel="noreferrer">{m.file}</a></td>
                    <td>{m.version ?? "–"}</td><td className="n">{m.n ?? "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
        <Card title="GitHub 연동 · Research Handoff">
          <p style={{ margin: "0 0 8px" }}>
            <a href={repo} target="_blank" rel="noreferrer">{snap.source.repo}</a> · <a href={`${repo}/pulls`} target="_blank" rel="noreferrer">Pull requests</a> · <a href={`${repo}/actions`} target="_blank" rel="noreferrer">Actions (CI)</a> · 스냅샷 커밋 <code>{snap.source.commit}</code>
          </p>
          <ul style={{ margin: 0, paddingLeft: 18 }}>
            {snap.docs.map((d) => <li key={d.name}><a href={d.url} target="_blank" rel="noreferrer">{d.name}</a></li>)}
          </ul>
        </Card>
      </Grid>

      <Card title="연구 과제 레지스트리 (TASK_REGISTRY.md)">
        <div className="tbl-wrap scroll-y">
          <table className="tbl">
            <thead><tr><th>구간</th><th>ID</th><th>상태 / 우선순위</th><th>내용</th></tr></thead>
            <tbody>
              {[...snap.tasks].reverse().map((t, i) => (
                <tr key={i}><td className="muted">{t.section}</td><td><b>{t.id}</b></td><td style={{ whiteSpace: "normal" }}>{t.cols[0]}</td><td style={{ whiteSpace: "normal" }}>{t.cols.slice(1).join(" · ")}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </Page>
  );
}
