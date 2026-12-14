import { useEffect } from "react";

/**
 * Refetch after the tab regains focus or is shown again, while the last load
 * left errors on screen.
 *
 * The dev backend can be down while a page is open (restart, crash, slow
 * start-up). Without this, every page would stay on its error state until the
 * user reloaded by hand, even after the API was healthy again.
 *
 * `refresh` must be stable (wrap it in useCallback).
 */
export function useErrorRecovery(hasErrors: boolean, refresh: () => void) {
  useEffect(() => {
    if (!hasErrors) return;

    // A window focus event only reaches the visible tab, so it needs no check.
    const recover = () => refresh();
    // visibilitychange also fires when a tab is hidden; only refetch on show.
    const onVisibilityChange = () => {
      if (document.visibilityState === "visible") refresh();
    };

    window.addEventListener("focus", recover);
    document.addEventListener("visibilitychange", onVisibilityChange);
    return () => {
      window.removeEventListener("focus", recover);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }, [hasErrors, refresh]);
}
