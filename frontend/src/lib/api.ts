import { clearAccessToken, getAccessToken } from "@/lib/auth-storage";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** An error response from the API: the HTTP status plus the server's `detail` message. */
export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

// No automatic retries: a failed request fails once and the screen decides what to show.
export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  headers.set("Content-Type", "application/json");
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
    // FastAPI sends { detail: "..." }; validation errors send a list, so fall back to a generic message.
    const message = typeof data?.detail === "string" ? data.detail : "Request failed";
    throw new ApiError(response.status, message);
  }
  return data as T;
}
