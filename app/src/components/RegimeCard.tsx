import { Card, Grid, Stat, Tag } from "@/components/ui";
import { kst, krw, pp } from "@/lib/format";
import type { RegimeSummary } from "@/lib/types";

const TREND = { UP: "상승", SIDE: "횡보", DOWN: "하락" } as const;
const signed = (v: number) => `${v > 0 ? "+" : ""}${v.toFixed(2)}%p`;

export function RegimeCard({ r, error }: { r: RegimeSummary | null; error?: string }) {
  const title = <>오늘의 장세 <Tag>참고용 · 매매 미연결</Tag></>;
  if (!r) return <Card title={title}><p className="empty">{error ? `기록 읽기 실패: ${error}` : "첫 기록 전입니다."}</p></Card>;
  const t = r.today;
  const move = t.rate_dir === 1 ? "인상" : "인하";
  const hasRates = t.rate_dir != null && t.gap != null && t.gap_chg63 != null && t.rate_cum != null;
  return (
    <Card
      title={title}
      note={`${t.day} 기준 (전날까지의 값만 사용) · 갱신 ${kst(r.updated_utc)} · 출처 업비트, 뉴욕 연준, 미국 재무부${r.error ? ` · 일부 자료 수신 실패 (${r.error})` : ""}`}
    >
      <Grid cols={4}>
        <Stat label="비트코인 추세" value={TREND[t.trend]} tone={t.trend === "UP" ? "up" : t.trend === "DOWN" ? "down" : ""} hint={`${r.since} 기록 이후 ${r.trend_days}일 연속`} />
        <Stat label="200일 평균 대비" value={pp(t.dist_pct, 1)} hint={`평균 ${krw(t.sma200)} · 20일 변동성 연 ${t.vol20_pct.toFixed(0)}%`} />
        <Stat
          label="미국 기준금리"
          value={hasRates ? (t.holding ? "동결" : `${move} ${t.rate_streak}회 연속`) : "–"}
          hint={hasRates ? `상단 ${t.target_upper!.toFixed(2)}% · 첫 ${move} ${t.days_since_first}일째 · 누적 ${signed(t.rate_cum!)} · 마지막 변경 ${t.days_since_last}일 전` : "자료 대기"}
        />
        <Stat
          label="2년물 − 기준금리"
          value={hasRates ? signed(t.gap!) : "–"}
          hint={hasRates ? `${t.gap! > 0.125 ? "시장이 더 높은 금리를 반영" : t.gap! < -0.125 ? "시장이 더 낮은 금리를 반영" : "기준금리와 비슷"} · 3개월 변화 ${signed(t.gap_chg63!)}` : "자료 대기"}
        />
      </Grid>
      <p style={{ marginBottom: 0 }}>
        {r.since} 이후 상승 {r.counts.UP}일 · 횡보 {r.counts.SIDE}일 · 하락 {r.counts.DOWN}일. 과거 검증에서 이 추세 구분은 다음 수익을 예측하지 못했고, 장세에 따라 매수를 멈추는 규칙도 합격하지 못했습니다. 그리드 성적을 해석할 때만 참고하세요.
      </p>
    </Card>
  );
}
