/** @type {import('tailwindcss').Config} */
const blueScale = Object.fromEntries(
  [50, 100, 200, 300, 400, 500, 600, 700, 800, 900].map((shade) => [
    shade,
    `rgb(var(--vx-blue-${shade}) / <alpha-value>)`,
  ])
);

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
        // Semantic ink scale. The main text colour flips with the theme through
        // the CSS variables in index.css, so text-ink-900 works in both modes.
        ink: {
          900: "var(--vx-ink)",
          800: "var(--vx-ink)",
          700: "var(--vx-ink-2)",
          600: "var(--vx-ink-2)",
          500: "var(--vx-ink-soft)",
          400: "var(--vx-ink-soft)",
          300: "var(--vx-ink-soft)",
          200: "var(--vx-line)",
          50: "var(--vx-ink)",
        },
        // Semantic surfaces driven by CSS variables (see index.css).
        canvas: {
          DEFAULT: "var(--vx-canvas)",
          dark: "var(--vx-canvas)",
        },
        surface: {
          DEFAULT: "var(--vx-surface)",
          dark: "var(--vx-surface)",
        },
        elevated: {
          DEFAULT: "var(--vx-elevated)",
          dark: "var(--vx-elevated)",
        },
        line: {
          DEFAULT: "var(--vx-line)",
          dark: "var(--vx-line)",
        },
        success: "rgb(var(--vx-success) / <alpha-value>)",
        warning: "rgb(var(--vx-warning) / <alpha-value>)",
        danger: "rgb(var(--vx-danger) / <alpha-value>)",
        // Existing components use the blue scale for primary accents. It is
        // mapped to the indigo palette through CSS variables so light and dark
        // modes can use different primary shades without touching each page.
        blue: blueScale,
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
        card: "var(--vx-shadow-card)",
        pop: "var(--vx-shadow-pop)",
        inset: "inset 0 1px 2px rgba(23, 32, 51, 0.06)",
      },
      borderRadius: {
        xl: "14px",
        "2xl": "18px",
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
