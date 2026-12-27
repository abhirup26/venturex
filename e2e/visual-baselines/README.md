# Visual regression baselines

These PNG files are the approved reference screenshots for `e2e/visual.spec.ts`
(Playwright configuration: `e2e/playwright.visual.config.ts`).

## Platform and browser policy

- **Browser:** Playwright's bundled Chromium only (one project: `chromium`,
  Desktop Chrome device with an explicit viewport). Firefox and WebKit are not
  used for baselines.
- **Created on:** macOS (Darwin, arm64), December 2026.
- **Scale:** `deviceScaleFactor: 1`, `scale: "css"`, viewport 1440×900 for
  desktop and 390×844 for mobile. Screenshots are viewport-sized, not full page.
- **Fonts:** Inter is self-hosted from `@fontsource/inter` and awaited before
  each screenshot.
- **Motion:** `reducedMotion: "reduce"` plus a fixed settle wait after charts
  mount.

PNG output depends on the browser build, OS text rasterisation and native form
controls. Treat these files as **specific to Chromium on macOS arm64 at scale 1**.
If the suite runs on another operating system (for example a Linux CI image),
generate a separate baseline set on that platform
(`npx playwright test --config e2e/playwright.visual.config.ts --update-snapshots`)
and keep both sets platform-scoped; do not copy baselines across platforms.

## Coverage

| Baseline | Viewport | Theme |
| --- | --- | --- |
| `dashboard-{light,dark}.png` | 1440×900 | light, dark |
| `dashboard-charts-{light,dark}.png` | 1440×900 | light, dark |
| `revenue-{light,dark}.png` | 1440×900 | light, dark |
| `revenue-charts-{light,dark}.png` | 1440×900 | light, dark |
| `finance-{light,dark}.png` | 1440×900 | light, dark |
| `finance-charts-{light,dark}.png` | 1440×900 | light, dark |
| `reports-{light,dark}.png` | 1440×900 | light, dark |
| `market-research-{light,dark}.png` | 1440×900 | light, dark |
| `market-ranking-{light,dark}.png` | 1440×900 | light, dark |
| `dashboard-{light,dark}-mobile.png` | 390×844 | light, dark |
| `revenue-{light,dark}-mobile.png` | 390×844 | light, dark |
| `market-research-{light,dark}-mobile.png` | 390×844 | light, dark |
| `navigation-{light,dark}-mobile.png` | 390×844 | light, dark |

## Masking

Only live data values are masked, using `data-visual-mask` in the app and a
visibility:hidden style injected by the test:

- `period` — the reporting date range in the page header.
- `import-summary` / `import-count` — imported-record counters.
- `kpi-value` / `table-count` / `table-rows` — report counters and the
  user-imported market-research/competitor rows, which change whenever the
  functional E2E suite uploads a file.

Cards, headings, filters, chart tooltips/layout, table headers and navigation
remain unmasked and are compared pixel by pixel. The masked elements keep their
layout space, so page geometry is still verified.

## Updating

```bash
npx playwright test --config e2e/playwright.visual.config.ts --update-snapshots
```

Review every changed PNG before committing. `maxDiffPixels` is 40, animations
are disabled, and the caret is hidden.
