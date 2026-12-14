import { NextResponse } from "next/server";
import { loadAll } from "@/lib/data";

export const dynamic = "force-dynamic";

export async function GET() {
  const { market, source, gate, snap } = await loadAll();
  return NextResponse.json({
    ok: market.ok,
    market: { asOf: market.radar?.asOf ?? null, received: market.radar?.coverage.received ?? 0, errors: market.errors, latencyMs: market.latencyMs },
    research: { source: source.kind, detail: source.detail, error: source.error ?? null, commit: snap.source.commit },
    paper: { source: source.paper?.kind ?? null, scoredHours: snap.paper.scored_hours, updated: snap.paper.updated_utc, error: source.paper?.error ?? null },
    newPaperOrders: gate,
    liveOrders: "disabled",
  });
}
