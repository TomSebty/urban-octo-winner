/**
 * Browser storage for the JWT access token (issue #15).
 *
 * Choice: keep the token in memory and mirror it to sessionStorage so it
 * survives a page refresh.
 * - sessionStorage is per tab and is cleared when the tab closes.
 * - Tradeoff: any JavaScript on the page can read it, so an XSS bug could
 *   leak the token. An httpOnly cookie would be safer, but #32 sends the
 *   token as an `Authorization: Bearer` header from the browser, which
 *   needs JavaScript to read it.
 * - Everyone goes through these three functions, so moving to cookies
 *   later only changes this file.
 *
 * Browser-only: on the server these do nothing and return null. Call them
 * from event handlers or useEffect, not while rendering.
 *
 * Never log the token value.
 */

const STORAGE_KEY = "brandvoice.accessToken";

let memoryToken: string | null = null;

function isBrowser(): boolean {
  return typeof window !== "undefined";
}

function readStorage(): string | null {
  try {
    return window.sessionStorage.getItem(STORAGE_KEY);
  } catch {
    // Storage can be blocked, e.g. by privacy settings.
    return null;
  }
}

function writeStorage(token: string | null): void {
  try {
    if (token === null) {
      window.sessionStorage.removeItem(STORAGE_KEY);
    } else {
      window.sessionStorage.setItem(STORAGE_KEY, token);
    }
  } catch {
    // Fall back to memory only.
  }
}

export function getAccessToken(): string | null {
  if (!isBrowser()) return null;
  if (memoryToken === null) {
    memoryToken = readStorage();
  }
  return memoryToken;
}

export function setAccessToken(token: string): void {
  if (!isBrowser()) return;
  memoryToken = token;
  writeStorage(token);
}

export function clearAccessToken(): void {
  if (!isBrowser()) return;
  memoryToken = null;
  writeStorage(null);
}
