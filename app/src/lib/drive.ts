import "server-only";
import crypto from "node:crypto";

// Minimal read-only Google Drive client using a service account (no SDK dependency).
// Env: GOOGLE_SERVICE_ACCOUNT_EMAIL, GOOGLE_SERVICE_ACCOUNT_KEY, KALMAN_DRIVE_FOLDER_ID.

const SCOPE = "https://www.googleapis.com/auth/drive.readonly";
let cachedToken: { token: string; exp: number } | null = null;

export function driveConfigured(): boolean {
  return Boolean(
    process.env.GOOGLE_SERVICE_ACCOUNT_EMAIL &&
      process.env.GOOGLE_SERVICE_ACCOUNT_KEY &&
      process.env.KALMAN_DRIVE_FOLDER_ID,
  );
}

const b64url = (b: Buffer | string) =>
  Buffer.from(b).toString("base64").replace(/=+$/, "").replace(/\+/g, "-").replace(/\//g, "_");

async function accessToken(): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  if (cachedToken && cachedToken.exp - 60 > now) return cachedToken.token;
  const email = process.env.GOOGLE_SERVICE_ACCOUNT_EMAIL!;
  const key = process.env.GOOGLE_SERVICE_ACCOUNT_KEY!.replace(/\\n/g, "\n");
  const header = b64url(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const claim = b64url(
    JSON.stringify({ iss: email, scope: SCOPE, aud: "https://oauth2.googleapis.com/token", iat: now, exp: now + 3600 }),
  );
  const sig = b64url(crypto.createSign("RSA-SHA256").update(`${header}.${claim}`).sign(key));
  const res = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer",
      assertion: `${header}.${claim}.${sig}`,
    }),
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`Drive auth ${res.status}`);
  const j = (await res.json()) as { access_token: string; expires_in: number };
  cachedToken = { token: j.access_token, exp: now + j.expires_in };
  return j.access_token;
}

/** Read a JSON file by name from the configured Drive folder. Returns null if absent. */
export async function readDriveJson<T>(name: string): Promise<{ data: T; modified: string } | null> {
  const token = await accessToken();
  const folder = process.env.KALMAN_DRIVE_FOLDER_ID!;
  const q = `'${folder.replace(/'/g, "")}' in parents and name = '${name.replace(/'/g, "")}' and trashed = false`;
  const list = await fetch(
    `https://www.googleapis.com/drive/v3/files?${new URLSearchParams({
      q,
      fields: "files(id,name,modifiedTime)",
      orderBy: "modifiedTime desc",
      pageSize: "1",
      supportsAllDrives: "true",
      includeItemsFromAllDrives: "true",
    })}`,
    { headers: { authorization: `Bearer ${token}` }, next: { revalidate: 300 } },
  );
  if (!list.ok) throw new Error(`Drive list ${list.status}`);
  const files = ((await list.json()) as { files: { id: string; modifiedTime: string }[] }).files;
  if (!files.length) return null;
  const file = await fetch(
    `https://www.googleapis.com/drive/v3/files/${files[0].id}?alt=media&supportsAllDrives=true`,
    { headers: { authorization: `Bearer ${token}` }, next: { revalidate: 300 } },
  );
  if (!file.ok) throw new Error(`Drive read ${file.status}`);
  return { data: (await file.json()) as T, modified: files[0].modifiedTime };
}
