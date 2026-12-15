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

  const response = await fetch(API_URL + path, { ...options, headers });
  const data = await response.json().catch(() => null);

  if (!response.ok) {
    // FastAPI sends { detail: "..." }; validation errors send a list, so fall back to a generic message.
    const message = typeof data?.detail === "string" ? data.detail : "Request failed";
    throw new ApiError(response.status, message);
  }
  return data as T;
}
