// Talks to the web server. The interface is in docs/design.md, section 5.

export const SERVER = "http://localhost:8080";
const TIMEOUT_MS = 10_000;

export type LoginResult =
  | { ok: true; token: string; expiresInSeconds: number }
  | { ok: false; error: "INVALID_CREDENTIALS" | "SERVER_UNREACHABLE" | "SERVER_ERROR" };

export type PolicyResult =
  | { kind: "policy"; policy: object; etag: string }
  | { kind: "unchanged" }
  | { kind: "error"; error: "INVALID_TOKEN" | "SERVER_UNREACHABLE" | "SERVER_ERROR" };

type Fetcher = (url: string, init: RequestInit) => Promise<Response>;

/** Undefined if there was no reply. */
async function call(fetcher: Fetcher, path: string, init: RequestInit): Promise<Response | undefined> {
  try {
    return await fetcher(SERVER + path, {
      ...init,
      cache: "no-store", // we handle If-None-Match ourselves
      credentials: "omit",
      redirect: "error",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return undefined;
  }
}

/** The reply's JSON object. Undefined if it is anything else: types are not checked at run time. */
async function readObject(response: Response): Promise<Record<string, unknown> | undefined> {
  try {
    const value: unknown = await response.json();
    return typeof value === "object" && value !== null && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : undefined;
  } catch {
    return undefined;
  }
}

export async function login(username: string, password: string, fetcher: Fetcher = fetch): Promise<LoginResult> {
  const response = await call(fetcher, "/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ username, password }),
  });
  if (!response) return { ok: false, error: "SERVER_UNREACHABLE" };
  if (response.status === 401) return { ok: false, error: "INVALID_CREDENTIALS" };

  const body = response.status === 200 ? await readObject(response) : undefined;
  const token = body?.["token"];
  const expiresIn = body?.["expires_in"];
  if (typeof token !== "string" || typeof expiresIn !== "number" || !(expiresIn > 0)) {
    return { ok: false, error: "SERVER_ERROR" };
  }
  return { ok: true, token, expiresInSeconds: expiresIn };
}

/** With the ETag of the policy we have, the server can answer that it is unchanged. */
export async function fetchPolicy(token: string, etag?: string, fetcher: Fetcher = fetch): Promise<PolicyResult> {
  const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
  if (etag !== undefined) headers["If-None-Match"] = etag;

  const response = await call(fetcher, "/policy", { headers });
  if (!response) return { kind: "error", error: "SERVER_UNREACHABLE" };
  if (response.status === 401) return { kind: "error", error: "INVALID_TOKEN" };
  if (response.status === 304 && etag !== undefined) return { kind: "unchanged" };

  const policy = response.status === 200 ? await readObject(response) : undefined;
  const newEtag = response.headers.get("ETag");
  if (!policy || !newEtag) return { kind: "error", error: "SERVER_ERROR" };
  return { kind: "policy", policy, etag: newEtag };
}
