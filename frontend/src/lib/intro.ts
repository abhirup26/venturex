/** The intro plays on every visit to the sign-in page, unless motion is reduced. */
export function shouldShowIntro(): boolean {
  if (typeof window === "undefined") return false;
  if (typeof window.matchMedia !== "function") return true;
  return !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}
