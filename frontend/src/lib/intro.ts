const INTRO_KEY = "venturex_intro_seen";

/** True after the intro has played once in this browser session. */
function introSeen(): boolean {
  try {
    return window.sessionStorage.getItem(INTRO_KEY) === "1";
  } catch {
    return false;
  }
}

export function markIntroSeen(): void {
  try {
    window.sessionStorage.setItem(INTRO_KEY, "1");
  } catch {
    // Storage can be blocked. The intro then plays again next time, which is safe.
  }
}

/** The intro plays on the first visit in a session, unless motion is reduced. */
export function shouldShowIntro(): boolean {
  if (typeof window === "undefined") return false;
  const reduced =
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  return !reduced && !introSeen();
}
