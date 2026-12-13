import { NextResponse } from "next/server";
import { loadAll } from "@/lib/data";

export const revalidate = 60;

export async function GET() {
  const { market, gate, alerts } = await loadAll();
  return NextResponse.json({ ...market, gate, alerts });
}
