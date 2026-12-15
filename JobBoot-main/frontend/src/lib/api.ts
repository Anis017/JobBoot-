export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Auth via cookie httpOnly posé par le backend : aucun token côté JS (plus de localStorage).
// Les anciennes fonctions restent exportées en no-op pour compatibilité des imports existants.
export function getToken(): string {
  return "";
}

export function setToken() {
  // Le cookie httpOnly est posé par /api/auth/login et /api/auth/register.
}

export function clearToken() {
  void logout().catch(() => undefined);
}

export async function logout(): Promise<void> {
  await fetch(`${API_URL}/api/auth/logout`, {
    method: "POST",
    credentials: "include",
  });
}

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
    credentials: options.credentials ?? "include",
  });

  if (res.status === 204) {
    return undefined as T;
  }

  const text = await res.text();
  let data: unknown = {};
  try {
    data = text ? JSON.parse(text) : {};
  } catch {
    data = { detail: text };
  }

  if (!res.ok) {
    const parsed = data as { detail?: unknown };
    const detailObj = parsed?.detail as { code?: string } | undefined;
    const detail =
      typeof parsed?.detail === "string"
        ? parsed.detail
        : detailObj?.code || JSON.stringify(parsed?.detail || "Request failed");
    throw new Error(detail);
  }

  return data as T;
}
