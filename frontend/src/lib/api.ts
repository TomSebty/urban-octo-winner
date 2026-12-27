import { clearAccessToken, getAccessToken } from "@/lib/auth-storage";
import type { CriticWarning } from "@/lib/post-formats";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** An error response from the API: the HTTP status plus the server's `detail` message. */
export class ApiError extends Error {
  status: number;
  /** The server's reason code, when it sends `detail: { code, message }` (e.g. file uploads). */
  code?: string;
  /** Banned-word hits when generate returned 422 with ?strict=true (#76). */
  warnings?: CriticWarning[];

  constructor(status: number, message: string, code?: string, warnings?: CriticWarning[]) {
    super(message);
    this.status = status;
    this.code = code;
    this.warnings = warnings;
  }
}

// No automatic retries: a failed request fails once and the screen decides what to show.
export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  // A file upload (FormData) keeps the browser's own multipart Content-Type, which carries the boundary.
  if (!(options.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const token = getAccessToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);

  const response = await fetch(API_URL + path, { ...options, headers });
  const data = await response.json().catch(() => null);

  // An expired or invalid token: forget it and send the user to log in again.
  if (response.status === 401 && token) {
    clearAccessToken();
    // A plain function can't use the router; a full page load also drops any stale screen state.
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination
    if (window.location.pathname !== "/login") window.location.assign("/login");
  }

  if (!response.ok) {
    // FastAPI sends { detail: "..." }, or { detail: { code, message } } when the screen needs the reason.
    // Validation errors send a list, so fall back to a generic message.
    const detail = data?.detail;
    const message =
      typeof detail === "string" ? detail : typeof detail?.message === "string" ? detail.message : "Request failed";
    const code = typeof detail?.code === "string" ? detail.code : undefined;
    const warnings = Array.isArray(detail?.warnings) ? (detail.warnings as CriticWarning[]) : undefined;
    throw new ApiError(response.status, message, code, warnings);
  }
  return data as T;
}
