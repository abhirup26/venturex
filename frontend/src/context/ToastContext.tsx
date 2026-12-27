import { useCallback, useMemo, useRef, useState } from "react";
import type { ReactNode } from "react";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";

import {
  ToastContext,
  type ToastContextValue,
  type ToastItem,
  type ToastTone,
} from "@/context/toast-context";

const TONE_STYLES: Record<ToastTone, string> = {
  success:
    "border-emerald-200 bg-emerald-50 text-emerald-900 dark:border-emerald-500/30 dark:bg-emerald-500/15 dark:text-emerald-100",
  error:
    "border-red-200 bg-red-50 text-red-900 dark:border-red-500/30 dark:bg-red-500/15 dark:text-red-100",
  warning:
    "border-amber-200 bg-amber-50 text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/15 dark:text-amber-100",
  info: "border-blue-200 bg-blue-50 text-blue-900 dark:border-blue-500/30 dark:bg-blue-500/15 dark:text-blue-100",
};

function ToastIcon({ tone }: { tone: ToastTone }) {
  if (tone === "success")
    return <CheckCircle2 size={16} className="text-emerald-600 dark:text-emerald-400" />;
  if (tone === "error") return <XCircle size={16} className="text-red-600 dark:text-red-400" />;
  if (tone === "warning")
    return <AlertTriangle size={16} className="text-amber-600 dark:text-amber-400" />;
  return <Info size={16} className="text-blue-600 dark:text-blue-400" />;
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const nextId = useRef(1);

  const dismiss = useCallback((id: number) => {
    setItems((current) => current.filter((item) => item.id !== id));
  }, []);

  const toast = useCallback(
    (tone: ToastTone, title: string, message?: string) => {
      const id = nextId.current++;
      setItems((current) => [...current.slice(-4), { id, tone, title, message }]);
      const timeout = tone === "error" ? 7000 : 4500;
      window.setTimeout(() => dismiss(id), timeout);
    },
    [dismiss]
  );

  const value = useMemo<ToastContextValue>(
    () => ({
      toast,
      success: (title, message) => toast("success", title, message),
      error: (title, message) => toast("error", title, message),
      warning: (title, message) => toast("warning", title, message),
      info: (title, message) => toast("info", title, message),
    }),
    [toast]
  );

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        className="pointer-events-none fixed right-4 top-4 z-[100] flex w-[min(360px,calc(100vw-2rem))] flex-col gap-2"
        aria-live="polite"
        aria-atomic="false"
      >
        {items.map((item) => (
          <div
            key={item.id}
            role={item.tone === "error" || item.tone === "warning" ? "alert" : "status"}
            className={`pointer-events-auto flex items-start gap-2.5 rounded-xl border px-3.5 py-3 shadow-pop ${TONE_STYLES[item.tone]}`}
          >
            <span className="mt-0.5 shrink-0">
              <ToastIcon tone={item.tone} />
            </span>
            <div className="min-w-0 flex-1">
              <p className="text-xs font-semibold leading-snug">{item.title}</p>
              {item.message && (
                <p className="mt-0.5 break-words text-xs leading-relaxed opacity-80">
                  {item.message}
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => dismiss(item.id)}
              className="rounded p-0.5 opacity-60 hover:bg-black/5 hover:opacity-100 dark:hover:bg-white/10"
              aria-label="Dismiss notification"
            >
              <X size={13} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
