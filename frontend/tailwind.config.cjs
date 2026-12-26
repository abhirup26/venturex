/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        navy: {
          50: "#eef2f9",
          100: "#d9e2f1",
          200: "#b3c4e3",
          300: "#8099c7",
          400: "#5a76a8",
          500: "#3e598c",
          600: "#2f4672",
          700: "#243758",
          800: "#182744",
          900: "#101d33",
          950: "#0b1729",
        },
        ink: {
          900: "#0f172a",
          800: "#1e293b",
          700: "#334155",
          600: "#475569",
          500: "#64748b",
          400: "#94a3b8",
          300: "#cbd5e1",
          200: "#e2e8f0",
          50: { DEFAULT: "#f8fafc", dark: "#0b1220" },
        },
        // Semantic surfaces. Light values sit on an off-white canvas; dark
        // values sit on a deep charcoal-navy canvas with elevated panels.
        canvas: {
          DEFAULT: "#f4f6fa",
          dark: "#0a0f1c",
        },
        surface: {
          DEFAULT: "#ffffff",
          dark: "#111a2b",
        },
        elevated: {
          DEFAULT: "#ffffff",
          dark: "#16203a",
        },
        line: {
          DEFAULT: "#e5e9f2",
          dark: "rgba(148, 163, 184, 0.14)",
        },
        blue: {
          50: "#eff6ff",
          100: "#dbeafe",
          200: "#bfdbfe",
          300: "#93c5fd",
          400: "#60a5fa",
          500: "#3b82f6",
          600: "#2563eb",
          700: "#1d4ed8",
          800: "#1e40af",
          900: "#1e3a8a",
        },
      },
      fontFamily: {
        sans: [
          "Inter",
          "ui-sans-serif",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "Helvetica Neue",
          "Arial",
          "sans-serif",
        ],
        mono: ["ui-monospace", "SFMono-Regular", "Menlo", "Monaco", "Consolas", "monospace"],
      },
      boxShadow: {
        card: "0 1px 2px rgba(15, 23, 42, 0.04), 0 1px 3px rgba(15, 23, 42, 0.06)",
        pop: "0 12px 32px -8px rgba(15, 23, 42, 0.18), 0 2px 8px rgba(15, 23, 42, 0.06)",
        inset: "inset 0 1px 2px rgba(15, 23, 42, 0.06)",
      },
      fontSize: {
        "2xs": ["0.625rem", { lineHeight: "1rem" }],
      },
      transitionTimingFunction: {
        "out-expo": "cubic-bezier(0.16, 1, 0.3, 1)",
      },
    },
  },
  plugins: [],
};