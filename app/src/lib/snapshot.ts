import "server-only";
import { cache } from "react";
import bundled from "../../data/snapshot.json";
import { DRIVE_IDS, driveConfigured, readDriveJson } from "./drive";
import type { DataSource, Snapshot } from "./types";

/** Files the research / paper engines publish to the Drive folder. */
export const DRIVE_FILES = {
  snapshot: "kalman_snapshot.json",
  paper: "kalman_paper_state.json",
} as const;

export const loadSnapshot = cache(async (): Promise<{ snap: Snapshot; source: DataSource }> => {
  const base = bundled as unknown as Snapshot;
  const fetched_utc = new Date().toISOString();
  if (!driveConfigured()) {
    return {
      snap: base,
      source: { kind: "bundled", detail: `저장소 스냅샷 (${base.source.commit ?? "unknown"})`, fetched_utc },
    };
  }
  try {
    const [snapFile, paperFile] = await Promise.all([
      readDriveJson<Snapshot>(DRIVE_IDS.snapshot),
      readDriveJson<Snapshot["paper"]>(DRIVE_IDS.paper),
    ]);
    const snap: Snapshot = structuredClone(snapFile?.data?.schema === base.schema ? snapFile.data : base);
    if (paperFile?.data) snap.paper = { ...snap.paper, ...paperFile.data };
    return {
      snap,
      source: {
        kind: "drive",
        detail: `Google Drive · ${snapFile ? DRIVE_FILES.snapshot : "스냅샷 없음(저장소 사용)"}${
          paperFile ? ` · ${DRIVE_FILES.paper}` : ""
        }`,
        fetched_utc,
      },
    };
  } catch (e) {
    return {
      snap: base,
      source: { kind: "bundled", detail: "Drive 읽기 실패 → 저장소 스냅샷 사용", fetched_utc, error: String(e) },
    };
  }
});
