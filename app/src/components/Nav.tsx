"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

type Item = { href: string; label: string; ko: string };

/** Always visible: the live paper grids, the overview and problems. */
const MAIN: Item[] = [
  { href: "/grid", label: "Grid Manager", ko: "주문 및 그리드" },
  { href: "/", label: "Dashboard", ko: "자산 및 시장 종합" },
  { href: "/alerts", label: "Alert Center", ko: "시장·시스템 알림" },
];

/** Folded under "더 보기": opened only now and then. */
const MORE: Item[] = [
  { href: "/system", label: "System Monitor", ko: "데이터·엔진 상태" },
  { href: "/radar", label: "Market Radar", ko: "급락 및 반등 감지" },
  { href: "/signal", label: "AI Signal", ko: "매수·매도 후보 분석" },
  { href: "/capital", label: "Capital Manager", ko: "자금 배분·활용률" },
  { href: "/risk", label: "Risk Manager", ko: "손실 및 재고" },
  { href: "/research", label: "Research Lab", ko: "전략 개발·검증" },
  { href: "/performance", label: "Performance", ko: "전략 성과 비교" },
];

export function Nav({ alertCount }: { alertCount: number }) {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const [more, setMore] = useState(false);
  const isActive = (n: Item) => (n.href === "/" ? path === "/" : path.startsWith(n.href));
  // The page being viewed is never hidden, so the group stays open while one of its pages is active.
  const inMore = MORE.some(isActive);
  const showMore = more || inMore;
  const link = (n: Item) => {
    const active = isActive(n);
    return (
      <li key={n.href}>
        <Link href={n.href} className={active ? "active" : ""} onClick={() => setOpen(false)} aria-current={active ? "page" : undefined}>
          <span className="nl">{n.label}</span>
          <span className="nk">{n.ko}</span>
          {n.href === "/alerts" && alertCount > 0 && <span className="count">{alertCount}</span>}
        </Link>
      </li>
    );
  };
  return (
    <>
      <button className="menu-btn" aria-label="메뉴" aria-expanded={open} onClick={() => setOpen(!open)}>
        ☰
      </button>
      <nav className={`nav ${open ? "open" : ""}`} aria-label="KALMAN">
        <div className="brand">
          <span className="logo" aria-hidden>K</span>
          <div>
            <strong>KALMAN AI</strong>
            <span className="badge paper">Paper Trading</span>
          </div>
        </div>
        <ul>{MAIN.map(link)}</ul>
        <button className="nav-more" aria-expanded={showMore} aria-controls="nav-more-list" disabled={inMore} onClick={() => setMore(!more)}>
          <span>더 보기 ({MORE.length})</span>
          <span aria-hidden>{showMore ? "▾" : "▸"}</span>
        </button>
        <ul id="nav-more-list" hidden={!showMore}>{MORE.map(link)}</ul>
        <p className="nav-foot">연구·모의 전용. 실거래 주문 기능 없음.</p>
      </nav>
    </>
  );
}
