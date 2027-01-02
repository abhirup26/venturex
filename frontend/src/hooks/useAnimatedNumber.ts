import { useEffect, useRef, useState } from "react";

function motionAllowed(): boolean {
  if (typeof window === "undefined") return false;
  if (typeof window.matchMedia !== "function") return false;
  if (typeof window.requestAnimationFrame !== "function") return false;
  return !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Smoothly counts a numeric value when it changes. The first value is shown
 * immediately so a page load does not animate every number from zero.
 * Falls back to the final value when motion is reduced, during tests or when
 * the browser cannot animate.
 */
export function useAnimatedNumber(target: number | null, duration = 450): number | null {
  const [value, setValue] = useState<number | null>(target);
  const previousRef = useRef<number | null>(null);

  useEffect(() => {
    if (target === null || !Number.isFinite(target) || !motionAllowed()) {
      previousRef.current = target;
      setValue(target);
      return;
    }

    const previous = previousRef.current;
    if (previous === null || previous === target) {
      previousRef.current = target;
      setValue(target);
      return;
    }

    const from = previous;
    const startedAt = performance.now();
    let frame = 0;
    setValue(from);

    const tick = (now: number) => {
      const progress = Math.min(1, (now - startedAt) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      if (progress >= 1) {
        previousRef.current = target;
        setValue(target);
        return;
      }
      setValue(from + (target - from) * eased);
      frame = window.requestAnimationFrame(tick);
    };

    frame = window.requestAnimationFrame(tick);
    return () => window.cancelAnimationFrame(frame);
  }, [target, duration]);

  return value;
}
