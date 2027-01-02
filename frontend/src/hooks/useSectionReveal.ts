import { useLayoutEffect, type RefObject } from "react";

/** Sections and cards that fade up once, the first time they enter the viewport. */
const TARGET_SELECTOR = "section, .card, .kpi-card";

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    typeof window.matchMedia === "function" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

/**
 * Observe the current page's sections and cards. Each one reveals once and is
 * then unobserved, so scrolling up and down does not replay the animation.
 * Grouped siblings get a small stagger. Nothing is hidden when motion is
 * reduced or IntersectionObserver is unavailable (for example in tests).
 */
export function useSectionReveal(
  containerRef: RefObject<HTMLElement | null>,
  routeKey: string
) {
  useLayoutEffect(() => {
    const root = containerRef.current;
    if (!root) return;
    if (typeof IntersectionObserver === "undefined" || prefersReducedMotion()) return;

    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          const element = entry.target as HTMLElement;
          element.classList.add("vx-reveal-in");
          observer.unobserve(element);
          const delay = Number(element.dataset.vxRevealDelay ?? "0");
          if (delay > 0) {
            window.setTimeout(() => {
              element.style.transitionDelay = "";
            }, delay + 340);
          }
        }
      },
      { threshold: 0.06, rootMargin: "0px 0px -24px 0px" }
    );

    const register = (element: HTMLElement) => {
      if (element.dataset.vxReveal === "1") return;
      // A section that only wraps cards lets the cards animate instead, so the
      // group can stagger. Nested targets ride along with their ancestor.
      if (element.tagName === "SECTION" && element.querySelector(".card, .kpi-card")) {
        return;
      }
      let parent = element.parentElement;
      while (parent && parent !== root) {
        if (parent.dataset.vxReveal === "1") return;
        parent = parent.parentElement;
      }

      element.dataset.vxReveal = "1";
      element.classList.add("vx-reveal");

      const siblings = Array.from(element.parentElement?.children ?? []).filter(
        (node): node is HTMLElement =>
          node instanceof HTMLElement && node.matches(TARGET_SELECTOR)
      );
      const index = siblings.indexOf(element);
      if (index > 0) {
        const delay = Math.min(index, 6) * 45;
        element.style.transitionDelay = `${delay}ms`;
        element.dataset.vxRevealDelay = String(delay);
      }

      observer.observe(element);
    };

    const scan = () => {
      root.querySelectorAll<HTMLElement>(TARGET_SELECTOR).forEach(register);
    };

    scan();

    // Lazy charts and fetched sections mount after the first paint. Watch for
    // them so they reveal the same way, once.
    const mutation = new MutationObserver(scan);
    mutation.observe(root, { childList: true, subtree: true });

    return () => {
      mutation.disconnect();
      observer.disconnect();
    };
  }, [containerRef, routeKey]);
}
