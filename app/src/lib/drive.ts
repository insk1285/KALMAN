import "server-only";

// Read-only Google Drive access via "anyone with the link" file IDs: no credentials.
// The files live in the Drive folder "KALMAN App Data". Updating a file's content in
// Drive keeps its ID, so engines should overwrite these files rather than re-create them.
// Env overrides: KALMAN_DRIVE_SNAPSHOT_ID, KALMAN_DRIVE_PAPER_ID; KALMAN_DRIVE=off disables.

export const DRIVE_IDS = {
  snapshot: process.env.KALMAN_DRIVE_SNAPSHOT_ID || "1RKfYJP-r8-7_luGuVORx66jqnCk8l7lj",
  paper: process.env.KALMAN_DRIVE_PAPER_ID || "1EEC4NRcXsdF4lg8_5VZwTzvtRcge_wyr",
} as const;

export function driveConfigured(): boolean {
  return process.env.KALMAN_DRIVE !== "off";
}

/** Download a link-shared JSON file by ID. Returns null if Drive says it does not exist. */
export async function readDriveJson<T>(id: string): Promise<{ data: T; modified: string | null } | null> {
  const res = await fetch(
    `https://drive.usercontent.google.com/download?${new URLSearchParams({ id, export: "download" })}`,
    { next: { revalidate: 300 } },
  );
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`Drive read ${res.status}`);
  const text = await res.text();
  let data: T;
  try {
    data = JSON.parse(text) as T;
  } catch {
    // Unshared files return an HTML sign-in page instead of JSON.
    throw new Error("Drive 응답이 JSON이 아님 (링크 공유 해제 여부 확인)");
  }
  return { data, modified: res.headers.get("last-modified") };
}
