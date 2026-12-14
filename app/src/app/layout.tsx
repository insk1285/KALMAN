import type { Metadata, Viewport } from "next";
import { Nav } from "@/components/Nav";
import { loadAll } from "@/lib/data";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "KALMAN AI", template: "%s · KALMAN AI" },
  description: "KALMAN AI 투자 연구 플랫폼 — 시장 감시, 기회 탐색, 자금 관리, 전략 검증 (연구·모의 전용)",
  robots: { index: false, follow: false },
};

// Market data must never be served from a stale pre-rendered page.
export const dynamic = "force-dynamic";

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const { alerts } = await loadAll();
  const count = alerts.filter((a) => a.level === "critical" || a.level === "serious").length;
  return (
    <html lang="ko">
      <body>
        <Nav alertCount={count} />
        {children}
      </body>
    </html>
  );
}
