import axios, { AxiosError, InternalAxiosRequestConfig } from "axios";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const CSRF_COOKIE_NAME = "nexusrag_csrf_token";
const CSRF_HEADER_NAME = "X-CSRF-Token";
const MUTATING_METHODS = new Set(["post", "put", "patch", "delete"]);

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean;
}

let csrfTokenMemory: string | null = null;
let csrfFetchPromise: Promise<string> | null = null;
let refreshSessionPromise: Promise<void> | null = null;
let onUnauthorizedHandler: (() => void) | null = null;

export function registerUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorizedHandler = handler;
}

export function setCsrfToken(token: string | null) {
  csrfTokenMemory = token;
}

export function clearCsrfToken() {
  csrfTokenMemory = null;
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const cookies = document.cookie ? document.cookie.split("; ") : [];
  for (const entry of cookies) {
    const idx = entry.indexOf("=");
    if (idx === -1) continue;
    const key = decodeURIComponent(entry.slice(0, idx));
    if (key === name) {
      return decodeURIComponent(entry.slice(idx + 1));
    }
  }
  return null;
}

function getStoredCsrfToken(): string | null {
  return csrfTokenMemory || readCookie(CSRF_COOKIE_NAME);
}

// Separate bare client for CSRF bootstrap and token refresh so interceptors
// cannot recursively trigger refresh loops.
const bareAuthClient = axios.create({
  baseURL: `${API_BASE_URL}/api/v1`,
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 15000,
});

function captureCsrfFromResponse(headers: unknown, data: unknown) {
  if (headers && typeof headers === "object") {
    const hdrs = headers as Record<string, unknown>;
    const headerVal = hdrs["x-csrf-token"] || hdrs[CSRF_HEADER_NAME];
    if (typeof headerVal === "string" && headerVal.length > 0) {
      csrfTokenMemory = headerVal;
    }
  }
  if (data && typeof data === "object" && "csrf_token" in data) {
    const bodyVal = (data as { csrf_token?: unknown }).csrf_token;
    if (typeof bodyVal === "string" && bodyVal.length > 0) {
      csrfTokenMemory = bodyVal;
    }
  }
}

export async function ensureCsrfToken(): Promise<string> {
  const existing = getStoredCsrfToken();
  if (existing) {
    return existing;
  }
  if (!csrfFetchPromise) {
    csrfFetchPromise = bareAuthClient
      .get<{ csrf_token: string }>("/auth/csrf")
      .then((res) => {
        captureCsrfFromResponse(res.headers, res.data);
        return res.data.csrf_token;
      })
      .finally(() => {
        csrfFetchPromise = null;
      });
  }
  return csrfFetchPromise;
}

export async function refreshAuthSession(): Promise<void> {
  if (!refreshSessionPromise) {
    refreshSessionPromise = (async () => {
      const csrf = await ensureCsrfToken();
      const res = await bareAuthClient.post(
        "/auth/refresh",
        {},
        {
          headers: {
            [CSRF_HEADER_NAME]: csrf,
          },
        }
      );
      captureCsrfFromResponse(res.headers, res.data);
    })().finally(() => {
      refreshSessionPromise = null;
    });
  }
  return refreshSessionPromise;
}

export const apiClient = axios.create({
  baseURL: `${API_BASE_URL}/api/v1`,
  withCredentials: true,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 60000,
});

apiClient.interceptors.request.use(
  async (config) => {
    const method = (config.method || "get").toLowerCase();
    const url = config.url || "";
    if (MUTATING_METHODS.has(method) && !url.endsWith("/auth/csrf")) {
      const csrf = await ensureCsrfToken();
      if (csrf) {
        config.headers.set(CSRF_HEADER_NAME, csrf);
      }
    }
    return config;
  },
  (error) => Promise.reject(error)
);

function shouldSkipRefresh(url: string): boolean {
  return (
    url.includes("/auth/login") ||
    url.includes("/auth/register") ||
    url.includes("/auth/refresh") ||
    url.includes("/auth/logout") ||
    url.includes("/auth/csrf")
  );
}

apiClient.interceptors.response.use(
  (response) => {
    captureCsrfFromResponse(response.headers, response.data);
    return response;
  },
  async (error: AxiosError) => {
    const statusCode = error.response?.status;
    const originalRequest = error.config as RetryableRequestConfig | undefined;

    if (statusCode !== 401 || typeof window === "undefined") {
      return Promise.reject(error);
    }

    const requestUrl = originalRequest?.url || "";
    if (!originalRequest || originalRequest._retry || shouldSkipRefresh(requestUrl)) {
      return Promise.reject(error);
    }

    originalRequest._retry = true;
    try {
      await refreshAuthSession();
      const freshCsrf = getStoredCsrfToken();
      if (freshCsrf) {
        originalRequest.headers.set(CSRF_HEADER_NAME, freshCsrf);
      }
      return apiClient(originalRequest);
    } catch (refreshError) {
      clearCsrfToken();
      onUnauthorizedHandler?.();
      const isAuthRoute =
        window.location.pathname.startsWith("/login") ||
        window.location.pathname.startsWith("/register");
      if (!isAuthRoute) {
        window.location.href = "/login";
      }
      return Promise.reject(refreshError);
    }
  }
);

export function getErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail.map((d: { msg?: string }) => d.msg || "Validation error").join(", ");
    }
    return error.message || "An unexpected network error occurred.";
  }
  if (error instanceof Error) return error.message;
  return "An unknown error occurred.";
}
