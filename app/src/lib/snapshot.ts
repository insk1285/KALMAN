import "server-only";
import { cache } from "react";
import equitySeed from "../../data/grid-equity-seed.json";
import bundled from "../../data/snapshot.json";
import { DRIVE_IDS, driveConfigured, readDriveJson } from "./drive";
import { parseEquityCsv, type EquityRow } from "./grid-tracker";
import type { BooksSummary, DataSource, EtfSummary, GridSummary, LiveSummary, RegimeSummary, Snapshot } from "./types";

/** Files the research / paper engines publish. */
export const DRIVE_FILES = {
  snapshot: "kalman_snapshot.json",
  paper: "kalman_paper_state.json",
} as const;

/** The hourly GitHub Actions paper engine commits its state to this public branch. */
export const PAPER_STATE_URL =
  process.env.KALMAN_PAPER_STATE_URL ||
  "https://raw.githubusercontent.com/insk1285/KALMAN/kalman-paper-state/kalman_paper_state.json";

type Paper = Snapshot["paper"];

export const LIVE_URL = PAPER_STATE_URL.replace(/kalman_paper_state\.json$/, "live/summary.json");

/** G1 live-book paper summary (null until the engine's first run). */
export const loadLive = cache(async (): Promise<{ data: LiveSummary | null; error?: string }> => {
  try {
    const res = await fetch(LIVE_URL, { next: { revalidate: 60 }, signal: AbortSignal.timeout(8000) });
    if (res.status === 404) return { data: null };
    if (!res.ok) throw new Error(`live summary ${res.status}`);
    const j = (await res.json()) as LiveSummary;
    if (j.schema !== "kalman-live-paper/1" || j.paper_only !== true || j.actual_orders !== 0) throw new Error("live summary schema mismatch");
    return { data: j };
  } catch (e) {
    return { data: null, error: String(e) };
  }
});

const gridUrl = (id: "grid2" | "grid3") => PAPER_STATE_URL.replace(/kalman_paper_state\.json$/, `${id}/summary.json`);

/** Fixed-ladder grid summary, G2 or G3 (null until that grid's first run).
 *  Not cached: a revalidating cache serves the first visit after a quiet spell hours-old data. */
export const loadLadder = cache(async (id: "grid2" | "grid3"): Promise<{ data: GridSummary | null; error?: string }> => {
  try {
    const res = await fetch(gridUrl(id), { cache: "no-store", signal: AbortSignal.timeout(8000) });
    if (res.status === 404) return { data: null };
    if (!res.ok) throw new Error(`${id} summary ${res.status}`);
    const j = (await res.json()) as GridSummary;
    if (j.schema !== "kalman-grid-paper/1" || j.paper_only !== true || j.actual_orders !== 0) throw new Error(`${id} summary schema mismatch`);
    return { data: j };
  } catch (e) {
    return { data: null, error: String(e) };
  }
});

/** Account value per run: history recovered from the state branch up to 2026-12-28, then the engine's equity.csv. */
export const loadEquity = cache(async (id: "grid2" | "grid3"): Promise<EquityRow[]> => {
  const seed = equitySeed[id] as unknown as EquityRow[];
  try {
    const res = await fetch(PAPER_STATE_URL.replace(/kalman_paper_state\.json$/, `${id}/equity.csv`), { cache: "no-store", signal: AbortSignal.timeout(8000) });
    return res.ok ? [...seed, ...parseEquityCsv(await res.text())] : seed;
  } catch {
    return seed;
  }
});

const REGIME_URL = PAPER_STATE_URL.replace(/kalman_paper_state\.json$/, "regime/summary.json");

/** Daily market regime, information only (null until the first record). */
export const loadRegime = cache(async (): Promise<{ data: RegimeSummary | null; error?: string }> => {
  try {
    const res = await fetch(REGIME_URL, { next: { revalidate: 300 }, signal: AbortSignal.timeout(8000) });
    if (res.status === 404) return { data: null };
    if (!res.ok) throw new Error(`regime summary ${res.status}`);
    const j = (await res.json()) as RegimeSummary;
    if (j.schema !== "kalman-regime/1" || j.information_only !== true) throw new Error("regime summary schema mismatch");
    return { data: j };
  } catch (e) {
    return { data: null, error: String(e) };
  }
});

/** The daily E1 recorder commits to its own branch. */
export const ETF_URL =
  process.env.KALMAN_ETF_SUMMARY_URL || "https://raw.githubusercontent.com/insk1285/KALMAN/kalman-etf-state/etf/summary.json";

/** E1 ETF blend beside SPY and 60/40 (null until the first run). */
export const loadEtf = cache(async (): Promise<{ data: EtfSummary | null; error?: string }> => {
  try {
    const res = await fetch(ETF_URL, { next: { revalidate: 300 }, signal: AbortSignal.timeout(8000) });
    if (res.status === 404) return { data: null };
    if (!res.ok) throw new Error(`etf summary ${res.status}`);
    const j = (await res.json()) as EtfSummary;
    if (j.schema !== "kalman-etf/1" || j.paper_only !== true || j.actual_orders !== 0) throw new Error("etf summary schema mismatch");
    return { data: j };
  } catch (e) {
    return { data: null, error: String(e) };
  }
});

export const BOOKS_URL = PAPER_STATE_URL.replace(/kalman_paper_state\.json$/, "books/summary.json");

/** Order-book execution diagnostics (null until the first hourly snapshot exists). */
export const loadBooks = cache(async (): Promise<{ data: BooksSummary | null; error?: string }> => {
  try {
    const res = await fetch(BOOKS_URL, { next: { revalidate: 300 }, signal: AbortSignal.timeout(8000) });
    if (res.status === 404) return { data: null };
    if (!res.ok) throw new Error(`books summary ${res.status}`);
    const j = (await res.json()) as BooksSummary;
    if (j.schema !== "kalman-books-summary/1") throw new Error("books summary schema mismatch");
    return { data: j };
  } catch (e) {
    return { data: null, error: String(e) };
  }
});

async function readPaperFromGitHub(): Promise<Paper | null> {
  const res = await fetch(PAPER_STATE_URL, { next: { revalidate: 120 }, signal: AbortSignal.timeout(8000) });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`GitHub paper state ${res.status}`);
  const j = (await res.json()) as Paper & { schema?: string; paper_only?: boolean; actual_orders?: number };
  if (j.schema !== "kalman-paper-state/1" || j.paper_only !== true || j.actual_orders !== 0)
    throw new Error("paper state schema/paper-only check failed");
  return j;
}

export const loadSnapshot = cache(async (): Promise<{ snap: Snapshot; source: DataSource }> => {
  const base = bundled as unknown as Snapshot;
  const fetched_utc = new Date().toISOString();
  const useDrive = driveConfigured();

  const [snapR, ghR, drivePaperR] = await Promise.allSettled([
    useDrive ? readDriveJson<Snapshot>(DRIVE_IDS.snapshot) : Promise.resolve(null),
    readPaperFromGitHub(),
    useDrive ? readDriveJson<Paper>(DRIVE_IDS.paper) : Promise.resolve(null),
  ]);

  const snapFile = snapR.status === "fulfilled" ? snapR.value : null;
  const snap: Snapshot = structuredClone(snapFile?.data?.schema === base.schema ? snapFile.data : base);

  // Paper state: live engine (GitHub branch) > Drive copy > bundled initial state.
  let paper: DataSource["paper"];
  const ghPaper = ghR.status === "fulfilled" ? ghR.value : null;
  const ghError = ghR.status === "rejected" ? String(ghR.reason) : undefined;
  const drivePaper = drivePaperR.status === "fulfilled" ? drivePaperR.value?.data ?? null : null;
  if (ghPaper) {
    snap.paper = { ...snap.paper, ...ghPaper };
    paper = { kind: "github", detail: "모의 엔진 (GitHub kalman-paper-state)" };
  } else if (drivePaper) {
    snap.paper = { ...snap.paper, ...drivePaper };
    paper = { kind: "drive", detail: `Google Drive · ${DRIVE_FILES.paper}`, error: ghError };
  } else {
    paper = { kind: "bundled", detail: "초기 상태 (엔진 기록 없음)", error: ghError };
  }

  const snapError = snapR.status === "rejected" ? String(snapR.reason) : undefined;
  return {
    snap,
    source: {
      kind: snapFile ? "drive" : "bundled",
      detail: snapFile
        ? `Google Drive · ${DRIVE_FILES.snapshot}`
        : snapError
          ? "Drive 읽기 실패 → 저장소 스냅샷 사용"
          : `저장소 스냅샷 (${base.source.commit ?? "unknown"})`,
      fetched_utc,
      error: snapError,
      paper,
    },
  };
});
