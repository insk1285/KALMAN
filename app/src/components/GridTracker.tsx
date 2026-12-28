import type { ReactNode } from "react";
import { kst, krw, num, pct, pp, tone } from "@/lib/format";
import { EVAL_DAYS, trackGrid, type EquityRow } from "@/lib/grid-tracker";
import type { GridSummary } from "@/lib/types";

const won = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}₩${num(Math.abs(Math.round(x)))}`;
const span = (h: number) => (h >= 48 ? `${num(h / 24, 1)}일` : `${num(h, 1)}시간`);

function Bar({ value, label, kind = "" }: { value: number; label: string; kind?: string }) {
  const v = Math.max(0, Math.min(1, value)) * 100;
  return <div className={`gt-bar ${kind}`} role="meter" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(v)}><i style={{ width: `${v}%` }} /></div>;
}

function Panel({ accent, label, aside, children }: { accent: string; label: string; aside?: ReactNode; children: ReactNode }) {
  return (
    <div className={`gt-panel gt-${accent}`}>
      <div className="gt-row"><h3>{label}</h3>{aside && <span className="gt-aside">{aside}</span>}</div>
      {children}
    </div>
  );
}

export function GridTracker({ name, g, history, error, now }: { name: string; g: GridSummary | null; history: EquityRow[]; error?: string; now: number }) {
  if (!g)
    return (
      <section className="gt">
        <header className="gt-head"><h2>{name}</h2><span className="gt-pill off">기록 없음</span></header>
        <p className="empty">{error ? `기록 읽기 실패: ${error}` : "첫 실행 전입니다. 엔진이 처음 실행되면 여기에 표시됩니다."}</p>
      </section>
    );
  const t = trackGrid(g, history, now);
  const r = g.rules;
  const a = g.account;
  const near = t.waiting[0];
  const nextSell = [...t.lots].sort((x, y) => x.toSellPct - y.toSellPct)[0];
  const facts: [string, string][] = [
    ["보유 원가", krw(t.cost)], ["현금", krw(a.cash_krw)], ["수수료", krw(a.fees_krw)],
    ["보유 계단", `${t.lots.length} / ${t.total}`], ["최대 보유", `${t.dd.maxHeld}계단`], ["매수 · 매도", `${a.buys} · ${a.sells}`],
    ["현재 낙폭", krw(t.dd.now)], ["최대 낙폭", krw(t.dd.max)], ["운영 기간", `${num(Math.floor(t.days))}일`],
  ];
  return (
    <section className="gt" aria-label={name}>
      <header className="gt-head">
        <div>
          <h2>{name}</h2>
          <p>{r.coins.length > 4 ? `${r.coins.length}개 코인` : r.coins.join(" · ")}, {num(r.step * 100, 1)}% 간격 {r.levels}계단</p>
        </div>
        <span className={`gt-pill ${t.stale ? "late" : ""}`}>{t.stale ? "기록 지연" : "추적 중"}</span>
      </header>

      <Panel accent={t.net >= 0 ? "up" : "down"} label="순손익" aside={`최고 ${won(t.dd.peak)}`}>
        <strong className={`gt-big ${tone(t.net)}`}>{won(t.net)}</strong>
        <p>실현 {won(t.realized)} · 평가 {won(t.floating)} · 수익률 {pp(a.return_pct)}</p>
        {!t.reconciles && <p className="down">실현과 평가의 합이 순손익과 맞지 않습니다. 장부를 확인하세요.</p>}
      </Panel>

      <Panel accent="target" label={`${EVAL_DAYS}일 목표: 연 3% 예금 이자`} aside={<b>{pct(t.progress, 0)}</b>}>
        <strong className="gt-mid"><span className={tone(t.net)}>{won(t.net)}</span> / {krw(t.target)}</strong>
        <Bar value={t.progress} label="목표 진행률" kind="target" />
        <p>{t.days >= EVAL_DAYS ? "평가 기간 종료" : `평가일 ${kst(t.evalAt).slice(0, 8)}`} · 오늘까지 예금 이자 {krw(t.accrued)}</p>
      </Panel>

      <dl className="gt-facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>

      <div className="gt-pair">
        <Panel accent="up" label="매수 대기">
          <strong className="gt-mid">{t.waiting.length}계단</strong>
          <p>{near ? <>가장 가까운 매수<br />{near.coin} {near.k}단, {pp(near.toBuyPct, 1)}</> : "모든 계단 보유 중"}</p>
          <Bar value={t.waiting.length / t.total} label="매수 대기 비율" kind="up" />
        </Panel>
        <Panel accent="sell" label="보유 · 매도 대기" >
          <strong className={`gt-mid ${tone(t.floating)}`}>{t.lots.length ? won(t.floating) : "0계단"}</strong>
          <p>{nextSell ? <>가장 가까운 매도<br />{nextSell.coin} {nextSell.k}단, {pp(nextSell.toSellPct, 1)}</> : <>보유 없음<br />전액 현금</>}</p>
          <Bar value={t.lots.length / t.total} label="보유 비율" kind="sell" />
        </Panel>
      </div>

      <Panel accent="plain" label={`왕복 ${t.trips}회 · 실현 ${won(t.realized)}`}>
        <p>{t.lastTrip ? `마지막: ${t.lastTrip.coin} ${t.lastTrip.k}단 ${won(t.lastTrip.pnl)}${t.lastTrip.hours != null ? `, ${span(t.lastTrip.hours)} 보유` : ""}` : "아직 완료된 왕복이 없습니다."}</p>
        <p>손절이 없어 왕복은 항상 이익으로 끝납니다. 손실은 보유 계단의 평가손익에 쌓입니다.</p>
      </Panel>

      <Panel accent="lots" label="보유 중인 계단" aside={`${t.lots.length}건 · 평가손익`}>
        {t.lots.length ? (
          <ul className="gt-lots" tabIndex={0} aria-label="보유 중인 계단 목록">
            {t.lots.map((l) => (
              <li key={`${l.coin}${l.k}`} title={`${kst(l.since)} 매수 · 매도 예정가 ₩${num(l.sell, 2)} · 도달 시 ${won(l.ifSold)}`}>
                <span>{l.coin} {l.k}단</span><span>₩{num(l.buy, 2)} → ₩{num(l.sell, 2)}</span><b className={tone(l.pnl)}>{won(l.pnl)}</b>
              </li>
            ))}
          </ul>
        ) : <p>보유 중인 계단이 없습니다.{near && ` ${near.coin}이 ₩${num(near.buy, 2)} 아래로 내려가면 매수합니다.`}</p>}
      </Panel>
      <p className="note">시세와 손익은 엔진 마지막 실행 {kst(g.last_run_utc)} 기준. 최고 손익과 낙폭은 실행 시점 {t.dd.points}개로 계산해 그 사이의 순간 변동은 빠집니다.</p>
    </section>
  );
}
