import { Moon, Sun } from "lucide-react";

import { useTheme } from "@/context/ThemeContext";

/**
 * Two-way light / dark switch. The effective theme follows the operating
 * system until the user picks one, then it stays fixed.
 */
export function ThemeSwitcher({ className = "" }: { className?: string }) {
  const { theme, setTheme } = useTheme();

  return (
    <div
      className={`flex items-center gap-0.5 rounded-lg border border-line bg-surface p-0.5 ${className}`}
      role="group"
      aria-label="Color theme"
    >
      <button
        type="button"
        onClick={() => setTheme("light")}
        aria-pressed={theme === "light"}
        aria-label="Use light theme"
        title="Light theme"
        className={`flex h-7 w-7 items-center justify-center rounded-md transition-colors ${
          theme === "light"
            ? "bg-blue-600 text-white shadow-sm"
            : "text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-white/5"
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
        className={`flex h-7 w-7 items-center justify-center rounded-md transition-colors ${
          theme === "dark"
            ? "bg-blue-600 text-white shadow-sm"
            : "text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-white/5"
        }`}
      >
        <Moon size={15} strokeWidth={2} />
      </button>
    </div>
  );
}