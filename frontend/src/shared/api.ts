/** Typed API client. The access token lives in memory only (never localStorage); persistence is the HttpOnly refresh
 *  cookie. Source idea: learnstick e820849e frontend/src/shared/api.ts (rewritten, accounts endpoints only).
 *
 *  The API is called SAME-ORIGIN (/api/...): in development Vite proxies /api to the backend, in production the web
 *  server does. That is what lets the host-only refresh cookie work identically in both. */

export interface Me {
  id: string;
  email: string | null;
  role: string;
  school_roles: string[];
  is_parent: boolean;
  display_name: string;
  first_name: string | null;
  last_name: string | null;
  username: string | null;
  email_unverified: boolean;
  must_change_password: boolean;
}

export interface UserRow {
  id: string;
  email: string | null;
  username: string | null;
  role: string;
  school_roles: string[];
  is_parent: boolean;
  display_name: string;
  first_name: string | null;
  last_name: string | null;
  active: boolean;
  must_change_password: boolean;
}

export interface ChildRow {
  id: string;
  display_name: string;
}

export interface NewUser {
  email?: string;
  first_name: string;
  last_name: string;
  role: string;
}

export class ApiError extends Error {
  status: number;
  detail: string;
  code: string | null;
  constructor(status: number, detail: string, code: string | null = null) {
    super(detail);
    this.status = status;
    this.detail = detail;
    this.code = code;
  }
}

const BASE = import.meta.env.VITE_API_BASE ?? "";
let accessToken: string | null = null;
let idleTimeoutSeconds: number | null = null;

export function setAccessToken(token: string | null): void {
  accessToken = token;
}
export function hasAccessToken(): boolean {
  return accessToken !== null;
}
export function getIdleTimeoutSeconds(): number | null {
  return idleTimeoutSeconds;
}

async function parseError(res: Response): Promise<ApiError> {
  let detail = res.statusText;
  let code: string | null = null;
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") detail = body.detail;
    else if (Array.isArray(body?.detail)) detail = body.detail.map((d: { msg?: string }) => d.msg).join("; ");
    if (typeof body?.error_code === "string") code = body.error_code;
  } catch {
    /* not JSON */
  }
  return new ApiError(res.status, detail, code);
}

interface TokenOut {
  access_token: string;
  idle_timeout_seconds: number | null;
}

function takeToken(t: TokenOut): void {
  accessToken = t.access_token;
  idleTimeoutSeconds = t.idle_timeout_seconds;
}

/** Trade the refresh cookie for a new access token. Resolves false when there is no valid session. */
export async function refreshSession(): Promise<boolean> {
  const res = await fetch(`${BASE}/api/auth/refresh`, { method: "POST", credentials: "include" });
  if (!res.ok) {
    accessToken = null;
    return false;
  }
  takeToken(await res.json());
  return true;
}

const NO_REFRESH = ["/api/auth/login", "/api/auth/refresh", "/api/auth/logout"];

async function request<T>(method: string, path: string, body?: unknown, retry = true): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    credentials: "include",
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (res.status === 401 && retry && !NO_REFRESH.includes(path)) {
    // The access token may just have expired: one silent refresh, then once more.
    if (await refreshSession()) return request<T>(method, path, body, false);
  }
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as T;
}

export const api = {
  async login(ident: string, password: string, rememberMe: boolean): Promise<void> {
    takeToken(await request<TokenOut>("POST", "/api/auth/login", { email: ident, password, remember_me: rememberMe }));
  },
  async logout(): Promise<void> {
    try {
      await request<{ ok: boolean }>("POST", "/api/auth/logout");
    } finally {
      accessToken = null;
    }
  },
  me: () => request<Me>("GET", "/api/auth/me"),
  changePassword: (current_password: string, new_password: string) =>
    request<{ ok: boolean }>("POST", "/api/auth/change-password", { current_password, new_password }),
  updateName: (first_name: string, last_name: string) =>
    request<Me>("PATCH", "/api/auth/me/name", { first_name, last_name }),
  admin: {
    listUsers: (q = "", role = "") => {
      const p = new URLSearchParams();
      if (q) p.set("q", q);
      if (role) p.set("role", role);
      const s = p.toString();
      return request<UserRow[]>("GET", `/api/admin/users${s ? `?${s}` : ""}`);
    },
    createUser: (u: NewUser) => request<UserRow & { temporary_password: string }>("POST", "/api/admin/users", u),
    setActive: (id: string, active: boolean) => request<UserRow>("PATCH", `/api/admin/users/${id}`, { active }),
    listChildren: (parentId: string) =>
      request<ChildRow[]>("GET", `/api/admin/parent-links?parent_id=${encodeURIComponent(parentId)}`),
    linkChild: (parent_id: string, child_id: string) =>
      request<{ ok: boolean }>("POST", "/api/admin/parent-links", { parent_id, child_id }),
    unlinkChild: (parent_id: string, child_id: string) =>
      request<{ ok: boolean }>("DELETE", "/api/admin/parent-links", { parent_id, child_id }),
    resetPassword: (id: string) =>
      request<{ temporary_password: string }>("POST", `/api/admin/users/${id}/reset-password`, {}),
  },
};
