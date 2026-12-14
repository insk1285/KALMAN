import { AutoRefresh } from "@/components/AutoRefresh";
import { Card, Grid, Page, Stat, Status } from "@/components/ui";
import { loadAll } from "@/lib/data";
import { kst } from "@/lib/format";

export const dynamic = "force-dynamic";
export const metadata = { title: "Alert Center" };

const AREA = { market: "시장", risk: "위험", system: "시스템", research: "연구" } as const;

export default async function Alerts() {
  const { alerts, market } = await loadAll();
  const by = (l: string) => alerts.filter((a) => a.level === l).length;
  return (
    <Page title="Alert Center" sub={`시장 및 시스템 알림 · 기준 ${kst(market.fetchedUtc)}`} aside={<AutoRefresh seconds={60} />}>
      <Grid cols={4}>
        <Stat label="위험" value={by("critical")} />
        <Stat label="주의" value={by("serious")} />
        <Stat label="관찰" value={by("warning")} />
        <Stat label="전체" value={alerts.length} />
      </Grid>
      <Card title="현재 알림" note="알림은 페이지를 열 때 계산됩니다. 푸시·메신저 전송은 상시 실행 서버 구축 후 연결 예정입니다.">
        {alerts.length === 0 && <p className="empty"><Status level="good">현재 알림 없음</Status></p>}
        {alerts.map((a) => (
          <div className="alert-row" key={a.id}>
            <Status level={a.level} />
            <span className="muted">{AREA[a.area]}</span>
            <div><b>{a.title}</b><span className="muted">{a.detail}</span></div>
          </div>
        ))}
      </Card>
    </Page>
  );
}
