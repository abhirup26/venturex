/** The intro plays on every open of the site, unless motion is reduced. */
export function shouldShowIntro(): boolean {
  if (typeof window === "undefined") return false;
  if (typeof window.matchMedia !== "function") return true;
  return !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

// The app-open intro plays before any route renders. When the first route is
// the sign-in page, that page must not play the intro a second time. A
// protected page that renders clears the flag, so a later sign-out still plays
// the intro before the sign-in page.
let startupLoginSkip = false;

/** Call right after the app-open intro ends, before the routes render. */
export function armStartupLoginSkip(): void {
  startupLoginSkip = true;
}

/** Clear the skip flag once a protected page is shown. */
export function clearStartupLoginSkip(): void {
  startupLoginSkip = false;
}

/**
 * Return true when the sign-in page should skip its own intro because the
 * app-open intro just played. The flag is used at most once.
 */
export function consumeStartupLoginSkip(): boolean {
  const skip = startupLoginSkip;
  startupLoginSkip = false;
  return skip;
}
