// SQLLab API client — by YASHXCHI
export type Engine = "mssql" | "mysql";
export type Cell = string | number | boolean | null;
export interface ResultSet { columns: string[]; rows: Cell[][]; truncated: boolean; rowCount: number }
export interface QueryResponse { ok: boolean; results: ResultSet[]; messages: string[]; error: string | null; elapsedMs: number; database?: string | null }
export interface Column { name: string; type: string }
export interface Table { name: string; columns: Column[] }
export interface DbInfo { name: string; tables: Table[] }
export interface SchemaResponse { current: string | null; databases: DbInfo[] }

const DEFAULT_BASE = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\\/$/, "");
function apiBase(): string {
  if (typeof window === "undefined") return DEFAULT_BASE;
  const params = new URLSearchParams(window.location.search);
  const supplied = params.get("api");
  if (supplied) {
    try {
      const u = new URL(supplied);
      if (u.protocol === "https:" && (u.hostname.endsWith(".trycloudflare.com") || u.hostname === "localhost")) {
        localStorage.setItem("sqllab.apiBase", u.origin);
        return u.origin;
      }
    } catch { /* ignore malformed shared links */ }
  }
  return localStorage.getItem("sqllab.apiBase") || DEFAULT_BASE;
}
const KEY = "sqllab.session";
let memToken: string | null = null;

function readToken(): string | null {
  try { return localStorage.getItem(KEY) || memToken; } catch { return memToken; }
}
function saveToken(t: string | null) {
  memToken = t;
  try { t ? localStorage.setItem(KEY, t) : localStorage.removeItem(KEY); } catch { /* private mode */ }
}
async function ensureToken(): Promise<string> {
  const have = readToken();
  if (have) return have;
  const r = await fetch(`${apiBase()}/api/session`, { method: "POST" });
  if (!r.ok) throw new Error("Could not start a session.");
  const { token } = await r.json();
  saveToken(token);
  return token;
}

async function call<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${apiBase()}${path}`, {
      ...init,
      headers: { "Content-Type": "application/json", "X-Session": await ensureToken() },
    });
  } catch {
    throw new Error("Cannot reach the SQLLab server. Check your connection and try again.");
  }
  if (res.status === 401 && retry) { saveToken(null); return call<T>(path, init, false); }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(data?.detail || `Server error (${res.status}).`);
  return data as T;
}

export const api = {
  schema: (e: Engine) => call<SchemaResponse>(`/api/schema?engine=${e}`),
  query: (engine: Engine, sql: string) =>
    call<QueryResponse>("/api/query", { method: "POST", body: JSON.stringify({ engine, sql }) }),
  reset: (engine: Engine) =>
    call<SchemaResponse>("/api/reset", { method: "POST", body: JSON.stringify({ engine }) }),
};
