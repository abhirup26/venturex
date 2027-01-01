// Client-side session helpers for the VentureX front end.
//
// The real session token is held by the browser in the HttpOnly
// `venturex_session` cookie, so JavaScript never sees or stores it. The only
// thing persisted locally is the signed-in display user, which the browser uses
// to render the layout before the backend confirms the session. The backend
// remains the source of truth for the role, the permissions and the page rules.

import type { UserItem } from "@/types/auth";

const USER_STORAGE_KEY = "venturex_user";
const TOKEN_STORAGE_KEY = "venturex_token";
const SIGNED_OUT_KEY = "venturex_signed_out";
// The trial server can need up to a minute to wake. A sign-out that could not
// reach it leaves a live cookie behind for that time. The mark keeps this tab
// signed out while that cookie may still exist.
const SIGNED_OUT_WINDOW_MS = 120000;

/** Read the cached display user. Returns null when nothing is cached. */
export function loadUser(): UserItem | null {
  try {
    const raw = window.localStorage.getItem(USER_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<UserItem>;
    if (!parsed || !parsed.username) return null;
    return parsed as UserItem;
  } catch {
    // Corrupt or blocked storage must not stop the app from loading.
    return null;
  }
}

/** Store the display user so the layout can render before the first request. */
export function saveUser(user: UserItem): void {
  try {
    window.localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(user));
  } catch {
    // Storage can be full or disabled; the session still works via the cookie.
  }
}

/** Remove the cached display user. Never writes the session token. */
export function clearSession(): void {
  try {
    window.localStorage.removeItem(USER_STORAGE_KEY);
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Nothing to clean up when storage is unavailable.
  }
}

/** Record that this tab signed out, so a leftover cookie cannot sign it back in. */
export function markSignedOut(): void {
  try {
    window.sessionStorage.setItem(SIGNED_OUT_KEY, String(Date.now()));
  } catch {
    // Storage can be disabled; sign-out still clears the local user.
  }
}

/** Clear the sign-out mark after a successful sign-in or a confirmed sign-out. */
export function clearSignedOutMark(): void {
  try {
    window.sessionStorage.removeItem(SIGNED_OUT_KEY);
  } catch {
    // Nothing to clean up when storage is unavailable.
  }
}

/** True when this tab signed out within the last two minutes. */
export function signedOutRecently(): boolean {
  try {
    const raw = window.sessionStorage.getItem(SIGNED_OUT_KEY);
    if (!raw) return false;
    const at = Number(raw);
    if (!Number.isFinite(at) || Date.now() - at > SIGNED_OUT_WINDOW_MS) {
      window.sessionStorage.removeItem(SIGNED_OUT_KEY);
      return false;
    }
    return true;
  } catch {
    return false;
  }
}