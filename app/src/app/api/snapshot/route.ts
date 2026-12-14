import { NextResponse } from "next/server";
import { loadSnapshot } from "@/lib/snapshot";

export const revalidate = 300;

export async function GET() {
  const { snap, source } = await loadSnapshot();
  return NextResponse.json({ source, snapshot: snap });
}
