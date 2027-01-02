import { Moon, Sun } from "lucide-react";

import { useContext } from "react";

import { ThemeContext } from "@/context/theme-context";

/**
 * Two-way light / dark switch. The effective theme follows the operating
 * system until the user picks one, then it stays fixed.
 */
export function ThemeSwitcher({ className = "" }: { className?: string }) {
  // Render nothing when no theme provider is mounted (for example a test that
  // renders the page directly) instead of throwing.
  const context = useContext(ThemeContext);
  if (!context) return null;
  const { theme, setTheme } = context;

  return (
    <div
      className={`flex items-center gap-0.5 rounded-[10px] border border-line bg-[var(--vx-surface)] p-0.5 ${className}`}
      role="group"
      aria-label="Color theme"
    >
      <button
        type="button"
        onClick={() => setTheme("light")}
        aria-pressed={theme === "light"}
        aria-label="Use light theme"
        title="Light theme"
        className={`flex h-7 w-7 items-center justify-center rounded-lg transition-[color,background-color,transform,box-shadow] duration-200 active:scale-95 ${
          theme === "light"
            ? "bg-blue-600 text-white shadow-sm"
            : "text-slate-500 hover:bg-slate-100 hover:text-ink-900 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-100"
        }`}
      >
        <Sun size={15} strokeWidth={2} />
      </button>
      <button
        type="button"
        onClick={() => setTheme("dark")}
        aria-pressed={theme === "dark"}
        aria-label="Use dark theme"
        title="Dark theme"
        className={`flex h-7 w-7 items-center justify-center rounded-lg transition-[color,background-color,transform,box-shadow] duration-200 active:scale-95 ${
          theme === "dark"
            ? "bg-blue-600 text-white shadow-sm"
            : "text-slate-500 hover:bg-slate-100 hover:text-ink-900 dark:text-slate-400 dark:hover:bg-white/5 dark:hover:text-slate-100"
        }`}
      >
        <Moon size={15} strokeWidth={2} />
      </button>
    </div>
  );
}
