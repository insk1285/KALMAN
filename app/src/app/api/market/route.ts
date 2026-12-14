import { NextResponse } from "next/server";
import { loadAll } from "@/lib/data";

export const dynamic = "force-dynamic";

export async function GET() {
  const { market, gate, alerts } = await loadAll();
  return NextResponse.json({ ...market, gate, alerts });
}
