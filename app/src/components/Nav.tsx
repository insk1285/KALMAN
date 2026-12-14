"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

export const NAV = [
  { href: "/", label: "Dashboard", ko: "자산 및 시장 종합" },
  { href: "/radar", label: "Market Radar", ko: "급락 및 반등 감지" },
  { href: "/signal", label: "AI Signal", ko: "매수·매도 후보 분석" },
  { href: "/grid", label: "Grid Manager", ko: "주문 및 그리드" },
  { href: "/capital", label: "Capital Manager", ko: "자금 배분·활용률" },
  { href: "/risk", label: "Risk Manager", ko: "손실 및 재고" },
  { href: "/research", label: "Research Lab", ko: "전략 개발·검증" },
  { href: "/performance", label: "Performance", ko: "전략 성과 비교" },
  { href: "/alerts", label: "Alert Center", ko: "시장·시스템 알림" },
  { href: "/system", label: "System Monitor", ko: "데이터·엔진 상태" },
];

export function Nav({ alertCount }: { alertCount: number }) {
  const path = usePathname();
  const [open, setOpen] = useState(false);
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
        <ul>
          {NAV.map((n) => {
            const active = n.href === "/" ? path === "/" : path.startsWith(n.href);
            return (
              <li key={n.href}>
                <Link href={n.href} className={active ? "active" : ""} onClick={() => setOpen(false)} aria-current={active ? "page" : undefined}>
                  <span className="nl">{n.label}</span>
                  <span className="nk">{n.ko}</span>
                  {n.href === "/alerts" && alertCount > 0 && <span className="count">{alertCount}</span>}
                </Link>
              </li>
            );
          })}
        </ul>
        <p className="nav-foot">연구·모의 전용. 실거래 주문 기능 없음.</p>
      </nav>
    </>
  );
}
