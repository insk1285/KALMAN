import type { RadarResult } from "./market-core";
import { kst } from "./format";
import type { DataSource, Snapshot } from "./types";

export type Level = "critical" | "serious" | "warning" | "good";
export interface Alert {
  id: string;
  level: Level;
  area: "market" | "risk" | "system" | "research";
  title: string;
  detail: string;
}

/** Wide spread = above 30bp AND more than one price tick (tick-limited low-priced coins are not flagged). */
export const isWideSpread = (c: { spreadBp: number | null; spreadTicks: number | null }) =>
  c.spreadBp !== null && c.spreadBp > 30 && (c.spreadTicks === null || c.spreadTicks > 1);

const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

export function marketParams(snap: Snapshot) {
  const p = snap.protocol;
  return { crashR24: Math.log(1 + p.crash_r24), crashR3: Math.log(1 + p.crash_r3), breadth: p.crash_breadth, ageHours: p.crash_age_hours, linkHours: 24 };
}

/** New-order gate for the paper engine view: blocked if data is incomplete or stale. */
export function dataGate(radar: RadarResult | null, expectedCoins: number) {
  if (!radar) return { open: false, reason: "시장 데이터 없음" };
  if (radar.coverage.received < expectedCoins) return { open: false, reason: `수신 ${radar.coverage.received}/${expectedCoins} 코인` };
  const lagH = (Date.now() - Date.parse(`${radar.asOf}Z`)) / 3_600_000 - 1;
  if (lagH > 1.5) return { open: false, reason: `마지막 완료봉 ${lagH.toFixed(1)}시간 지연` };
  if (radar.coverage.missingHours > 0) return { open: true, reason: `누락 시간봉 ${radar.coverage.missingHours}개 (거래없음 가능)` };
  return { open: true, reason: "정상" };
}

export function buildAlerts(snap: Snapshot, radar: RadarResult | null, marketErrors: string[], source: DataSource): Alert[] {
  const a: Alert[] = [];
  const p = snap.protocol;
  if (radar) {
    if (radar.breadthNow >= p.crash_breadth)
      a.push({ id: "breadth", level: "critical", area: "market", title: `시장 동시 급락 ${pct(radar.breadthNow)}`,
        detail: `감시 코인의 ${pct(radar.breadthNow)}가 24h ${pct(p.crash_r24)} 또는 3h ${pct(p.crash_r3)} 조건 충족 (기준 ${pct(p.crash_breadth)})` });
    else if (radar.breadthNow >= p.crash_breadth / 2)
      a.push({ id: "breadth", level: "warning", area: "market", title: `동시 하락 비율 상승 ${pct(radar.breadthNow)}`,
        detail: `연구 기준 ${pct(p.crash_breadth)}의 절반 이상` });
    if (radar.event?.linked) {
      a.push({ id: "event", level: radar.event.pastAgeGate ? "serious" : "warning", area: "market",
        title: radar.event.pastAgeGate ? `급락 사건 ${radar.event.ageHours}시간 경과 — 연구 매수 구간` : `급락 사건 진행 ${radar.event.ageHours}시간`,
        detail: `시작 ${kst(radar.event.start)} · 연구 조건: 사건 시작 ${p.crash_age_hours}시간 이후 + 주문 점수 ${p.score_floor * 100}% 이상` });
    }
    for (const c of radar.coins) {
      if (isWideSpread(c))
        a.push({ id: `spread-${c.coin}`, level: "warning", area: "risk", title: `${c.coin} 스프레드 ${c.spreadBp!.toFixed(0)}bp (${c.spreadTicks}틱)`, detail: "호가 공백 — 체결 가격 충격 주의" });
      if (c.depth1pctKrw !== null && c.depth1pctKrw < 5_000_000)
        a.push({ id: `depth-${c.coin}`, level: "warning", area: "risk", title: `${c.coin} 1% 호가 깊이 부족`, detail: `±1% 이내 ${(c.depth1pctKrw / 1e4).toFixed(0)}만원` });
      if (c.missingHours > 0)
        a.push({ id: `gap-${c.coin}`, level: "warning", area: "system", title: `${c.coin} 시간봉 ${c.missingHours}개 누락`, detail: "거래 없는 시간일 수 있음. 합성 캔들은 만들지 않음" });
    }
  }
  const gate = dataGate(radar, p.coins.length);
  if (!gate.open) a.push({ id: "gate", level: "critical", area: "system", title: "신규 모의 주문 차단", detail: gate.reason });
  for (const e of marketErrors) a.push({ id: `err-${e}`, level: "serious", area: "system", title: "시장 데이터 수신 오류", detail: e });
  if (source.error) a.push({ id: "drive", level: "serious", area: "system", title: "Drive 연구 결과 읽기 실패", detail: source.error });
  if (source.paper?.error)
    a.push({ id: "paper-src", level: "warning", area: "system", title: "모의 엔진 상태 읽기 실패", detail: source.paper.error });
  const overdue = snap.paper.open_lots.filter((l) => (Date.now() - Date.parse(l.entry_utc)) / 3.6e6 > p.time_exit_hours);
  if (overdue.length)
    a.push({ id: "overdue", level: "serious", area: "risk", title: `${p.time_exit_hours}h 초과 미회수 ${overdue.length}건`, detail: "Grid Manager에서 지연 사유 확인" });
  if (snap.paper.scored_hours === 0)
    a.push({ id: "prospective", level: "warning", area: "research", title: "독립 미래 검증 0시간",
      detail: `${p.version} 등록 이후 평가된 완료 시간봉 없음. 과거 순위를 운용 결정으로 해석하지 않음` });
  if (snap.paper.updated_utc && (Date.now() - Date.parse(snap.paper.updated_utc)) / 3.6e6 > 3)
    a.push({ id: "paper-stale", level: "serious", area: "system", title: "모의 엔진 상태 갱신 지연", detail: `마지막 갱신 ${kst(snap.paper.updated_utc)}` });
  const order: Level[] = ["critical", "serious", "warning", "good"];
  return a.sort((x, y) => order.indexOf(x.level) - order.indexOf(y.level));
}
