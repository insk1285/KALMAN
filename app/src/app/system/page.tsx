import { Card, Grid, Page, Stat, Status, Tag } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { kst, num } from "@/lib/format";
import { driveConfigured } from "@/lib/drive";
import { DRIVE_FILES } from "@/lib/snapshot";

export const dynamic = "force-dynamic";
export const metadata = { title: "System Monitor" };

const STATE: { name: string; state: string; level: "good" | "warning" | "serious" }[] = [
  { name: "백테스트 엔진", state: "구축", level: "good" },
  { name: "주문 확률 모델", state: "구축 · 추가 검증 필요", level: "warning" },
  { name: "급락 및 반등 분석", state: "구축 (앱 Market Radar 실시간)", level: "good" },
  { name: "전략 비교 엔진", state: "구축", level: "good" },
  { name: "모의 거래 엔진", state: "1차 구축 (연구 저장소)", level: "warning" },
  { name: "데이터 누락 복구", state: "구축 (G144)", level: "good" },
  { name: "호가 기반 체결 분석", state: "부분 구축", level: "warning" },
  { name: "자금 효율 분석", state: "구축", level: "good" },
  { name: "상시 데이터 수신 서버", state: "미구축", level: "serious" },
  { name: "통합 데이터베이스", state: "미구축 — Drive JSON으로 대체", level: "serious" },
  { name: "웹·모바일 UI", state: "이 앱 (1차)", level: "good" },
  { name: "알림 시스템", state: "화면 알림만 · 푸시 미구축", level: "warning" },
  { name: "실거래 연동", state: "범위 밖 (연결하지 않음)", level: "serious" },
];

export default async function System() {
  const { snap, source, market } = await loadAll();
  const r = market.radar;
  const lag = r ? (Date.now() - Date.parse(`${r.asOf}Z`)) / 3.6e6 - 1 : NaN;
  return (
    <Page title="System Monitor" sub="데이터 및 엔진 상태">
      <Grid cols={4}>
        <Stat label="시장 데이터" value={market.ok ? "정상" : "오류"} hint={`Upbit 공개 API · ${num(market.latencyMs)}ms`} tone={market.ok ? "" : "down"} />
        <Stat label="마지막 완료 시간봉" value={r ? kst(r.asOf).slice(3) : "–"} hint={Number.isFinite(lag) ? `지연 ${lag.toFixed(1)}h` : ""} />
        <Stat label="연구 결과 출처" value={source.kind === "drive" ? "Google Drive" : "저장소 스냅샷"} hint={source.detail} />
        <Stat label="실제 거래소 주문" value={`${snap.status.actual_exchange_orders}건`} hint="주문 API 미연결" />
      </Grid>

      <Grid cols={2}>
        <Card title="데이터 파이프라인">
          <div className="flow">
            <div><b>Upbit 공개 데이터</b><small>시간봉 · 호가 · 시세 (앱이 직접 조회, 캐시 15–120초)</small></div>
            <div><b>Research Engine</b><small>insk1285/KALMAN · GitHub Actions · 백테스트</small></div>
            <div><b>Paper Engine</b><small>GitHub Actions 30분마다(매시 12·42분) · G137.1 고정 엔진 → kalman-paper-state 브랜치</small></div>
            <div><b>Google Drive</b><small>{DRIVE_FILES.snapshot} · {DRIVE_FILES.paper}</small></div>
            <div><b>저장소 스냅샷</b><small>app/data/snapshot.json · 커밋 {snap.source.commit}</small></div>
            <div><b>KALMAN Web</b><small>Vercel · 대시보드 · 분석 · 알림</small></div>
          </div>
          <dl className="kv" style={{ marginTop: 12 }}>
            <dt>Drive 연결</dt><dd>{driveConfigured() ? <Status level={source.error ? "serious" : "good"}>{source.error ? "링크 공유 · 읽기 실패" : "링크 공유 · 정상"}</Status> : <Status level="warning">꺼짐 (KALMAN_DRIVE=off)</Status>}</dd>
            <dt>스냅샷 생성</dt><dd>{kst(snap.generated_utc)}</dd>
            <dt>과거 데이터 종료</dt><dd>{kst(snap.status.historical_cutoff_utc)}</dd>
            <dt>모의 엔진 갱신</dt><dd>{snap.paper.updated_utc ? kst(snap.paper.updated_utc) : "기록 없음"}</dd>
            <dt>모의 상태 출처</dt><dd><Status level={source.paper?.kind === "github" ? "good" : "warning"}>{source.paper?.detail ?? "–"}</Status></dd>
            <dt>증거 파일</dt><dd>CSV {snap.status.evidence_csv_files}개 · {num(snap.status.evidence_csv_rows)}행 · 스크립트 {snap.status.source_scripts}개</dd>
          </dl>
          {source.error && <p className="note">Drive 오류: {source.error}</p>}
          {source.paper?.error && <p className="note">모의 엔진 상태 오류: {source.paper.error}</p>}
        </Card>
        <Card title="기능 영역 현황">
          <table className="tbl">
            <tbody>
              {STATE.map((s) => <tr key={s.name}><td>{s.name}</td><td><Status level={s.level}>{s.state}</Status></td></tr>)}
            </tbody>
          </table>
        </Card>
      </Grid>

      <Card title="코인별 데이터 수신 상태">
        {market.errors.length > 0 && <p className="down">{market.errors.join(" · ")}</p>}
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>코인</th><th>마지막 완료봉</th><th className="n">누락 시간봉 (약 8일)</th><th className="n">스프레드</th><th>상태</th></tr></thead>
            <tbody>
              {snap.protocol.coins.map((coin) => {
                const c = r?.coins.find((x) => x.coin === coin);
                return (
                  <tr key={coin}>
                    <td>{coin}</td><td>{c ? kst(c.lastCompleted) : "–"}</td><td className="n">{c ? c.missingHours : "–"}</td>
                    <td className="n">{c?.spreadBp != null ? `${c.spreadBp.toFixed(1)}bp` : "–"}</td>
                    <td>{!c ? <Status level="critical">미수신</Status> : c.missingHours ? <Status level="warning">누락 있음</Status> : <Tag kind="ok">정상</Tag>}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
    </Page>
  );
}
