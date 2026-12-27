import { defineConfig, devices } from "@playwright/test";

// Visual regression configuration. Baselines live in e2e/visual-baselines and
// are updated only with --update-snapshots after an intentional design change.
//
// The tests log in like the functional suite, so they clear only the suite's own
// rate-limit buckets before each test (same rule as e2e/playwright.config.ts).
// Set VX_SKIP_AUTH_BUCKET_RESET=1 to skip that reset.

export default defineConfig({
  testDir: ".",
  testMatch: "visual.spec.ts",
  timeout: 120_000,
  expect: {
    timeout: 15_000,
    toHaveScreenshot: {
      animations: "disabled",
      caret: "hide",
      scale: "css",
      maxDiffPixels: 40,
    },
  },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["line"]],
  snapshotPathTemplate: "{testDir}/visual-baselines/{arg}{ext}",
  use: {
    baseURL: process.env.VX_BASE_URL ?? "http://localhost:5173",
    headless: true,
    ignoreHTTPSErrors: true,
    trace: "off",
    screenshot: "only-on-failure",
    reducedMotion: "reduce",
    deviceScaleFactor: 1,
  },
  projects: [
    {
      name: "chromium",
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 1440, height: 900 },
        deviceScaleFactor: 1,
      },
    },
  ],
});
