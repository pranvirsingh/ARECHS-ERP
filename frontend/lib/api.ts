import { getAccessToken, getRefreshToken, setTokens, clearTokens } from "./auth";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "";

let refreshPromise: Promise<string | null> | null = null;

async function fetchWithAuth(path: string, options: RequestInit = {}): Promise<Response> {
  const token = getAccessToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;

  let resp = await fetch(`${API_URL}${path}`, { ...options, headers });

  if (resp.status === 401) {
    const refreshToken = getRefreshToken();
    if (refreshToken) {
      if (!refreshPromise) {
        refreshPromise = (async () => {
          try {
            const refreshResp = await fetch(`${API_URL}/api/auth/refresh`, {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ refresh_token: refreshToken }),
            });
            if (refreshResp.ok) {
              const data = await refreshResp.json();
              setTokens(data.access_token, refreshToken);
              return data.access_token as string;
            } else {
              clearTokens();
              window.location.href = "/login";
              return null;
            }
          } finally {
            refreshPromise = null;
          }
        })();
      }
      const newToken = await refreshPromise;
      if (newToken) {
        headers["Authorization"] = `Bearer ${newToken}`;
        resp = await fetch(`${API_URL}${path}`, { ...options, headers });
      }
    }
  }

  return resp;
}

export const api = {
  get: (path: string) => fetchWithAuth(path),
  post: (path: string, body: unknown) =>
    fetchWithAuth(path, { method: "POST", body: JSON.stringify(body) }),
  put: (path: string, body: unknown) =>
    fetchWithAuth(path, { method: "PUT", body: JSON.stringify(body) }),
  patch: (path: string, body: unknown) =>
    fetchWithAuth(path, { method: "PATCH", body: JSON.stringify(body) }),
  delete: (path: string) => fetchWithAuth(path, { method: "DELETE" }),
};

/**
 * Unwrap a paginated API response to its items array.
 * Backend paginated endpoints return { items, total, page, page_size }.
 * Some endpoints return a plain array. This helper handles both.
 */
export function unwrapList<T = unknown>(data: unknown): T[] {
  if (Array.isArray(data)) return data as T[];
  if (data && typeof data === "object" && "items" in data) {
    const items = (data as { items: unknown }).items;
    if (Array.isArray(items)) return items as T[];
  }
  return [];
}

/**
 * GET a list endpoint and auto-unwrap pagination.
 * Returns [] on error so pages don't need null checks.
 */
export async function getList<T = unknown>(path: string): Promise<T[]> {
  try {
    const resp = await fetchWithAuth(path);
    if (!resp.ok) return [];
    return unwrapList<T>(await resp.json());
  } catch {
    return [];
  }
}

/**
 * Report a client-side error to the backend error log.
 * Fire-and-forget: does not throw if reporting fails.
 */
export async function reportClientError(payload: {
  error_type: string;
  error_message: string;
  stack?: string;
  module?: string;
  endpoint?: string;
  user_agent?: string;
  url?: string;
}): Promise<void> {
  try {
    await fetchWithAuth("/api/errors/client", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  } catch {
    // Swallow - we can't log errors about the error logger
  }
}
