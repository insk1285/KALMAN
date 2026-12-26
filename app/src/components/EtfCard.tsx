import { Card, Status, Tag } from "@/components/ui";
import { kst, pct, pp, tone } from "@/lib/format";
import type { EtfSummary } from "@/lib/types";

const HOLD = [["SPY", "미국 대형주"], ["QQQ", "나스닥 100"], ["TLT", "장기 국채"], ["IEF", "중기 국채"], ["GLD", "금"], ["CASH", "현금"]] as const;
const usd = (v: number) => `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export function EtfCard({ e, error, now }: { e: EtfSummary | null; error?: string; now: number }) {
  const title = <>E1 ETF 혼합 <Tag>모의 · 달러 기준</Tag></>;
  if (!e) return <Card title={title}><p className="empty">{error ? `기록 읽기 실패: ${error}` : "첫 기록 전입니다."}</p></Card>;
  // The recorder runs Tuesday to Saturday, so a healthy record is never more than about three days old.
  const late = now - Date.parse(e.checked_utc) > 4 * 86_400_000;
  const plan = e.upcoming ?? e.decision;
  return (
    <Card
      title={title}
      note={`마지막 확인 ${kst(e.checked_utc)} · 비용 0.1% 반영, 환율·세금 제외 · 1차 점검 ${e.reviews[0]}, 최종 판단 ${e.reviews[1]}`}
    >
      {(e.error || late) && <p><Status level="serious">{e.error ? `기록 중단: ${e.error}` : "기록이 4일 넘게 갱신되지 않았습니다"}</Status></p>}
      {e.accounts.length ? (
        <div className="tbl-wrap">
          <table className="tbl">
            <thead><tr><th>계좌</th><th className="n">평가금액</th><th className="n">수익률</th><th className="n">최대 낙폭</th><th className="n">비용</th></tr></thead>
            <tbody>
              {e.accounts.map((a) => (
                <tr key={a.id} className={a.id === "E1-BLEND" ? "hl" : ""}>
                  <td>{a.name}</td><td className="n">{usd(a.value_usd)}</td>
                  <td className={`n ${tone(a.return_pct)}`}>{pp(a.return_pct)}</td>
                  <td className="n">{pp(a.max_dd_pct)}</td><td className="n">{usd(a.cost_usd)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="empty">등록 완료 ({kst(e.registered_utc)}). 다음 미국 거래일 종가에 세 계좌가 각각 {usd(e.initial_usd)}로 시작합니다.</p>
      )}
      {plan && (
        <>
          <h3 style={{ fontSize: 13.5, margin: "16px 0 8px" }}>
            {e.upcoming ? `다음 거래일에 바꿀 비중 (${e.upcoming.decided} 종가로 결정)` : `이번 달 비중 (${e.decision!.decided} 결정, ${e.decision!.traded} 반영)`}
          </h3>
          <div className="tbl-wrap">
            <table className="tbl">
              <thead><tr>{HOLD.map(([k, ko]) => <th key={k} className="n">{ko} <span className="muted">{k === "CASH" ? "" : k}</span></th>)}</tr></thead>
              <tbody><tr>{HOLD.map(([k]) => <td key={k} className="n">{pct(plan.weights[k], 1)}</td>)}</tr></tbody>
            </table>
          </div>
        </>
      )}
      <p style={{ marginBottom: 0 }}>
        {e.started ? `${e.started}부터 ${e.sessions}거래일 기록. ` : ""}한 달에 한 번만 비중을 바꿉니다. 1년 기록으로는 우열을 가릴 수 없으므로 수익률보다 낙폭 차이를 보세요.
      </p>
    </Card>
  );
}
