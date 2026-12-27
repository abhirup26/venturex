import { defineConfig, devices } from "@playwright/test";

// The production login budget is 20 attempts per 15 minutes per client IP
// (docker-compose.yml, VENTUREX_AUTH_RATE_LIMIT_MAX_REQUESTS default 20).
//
// This browser suite logs in about 23 times from one address, so a full run
// would reach that budget and fail with 429 even though the limit is correct.
//
// e2e/venturex.spec.ts clears only the auth rate-limit bucket before each test,
// so the run does not hit the budget. That is a test-scoped reset of the suite's
// own counter: the production limit stays 20 per 15 minutes and the api and
// sensitive buckets are untouched.
//
// The limit itself is verified separately with a dedicated stack and a clean
// bucket (tests/test_phase12_remediation.py and a live check).
//
// Set VX_SKIP_AUTH_BUCKET_RESET=1 to skip the reset and test the raw budget.

export default defineConfig({
  testDir: ".",
  testMatch: "venturex.spec.ts",
  timeout: 60_000,
  expect: { timeout: 10_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["line"]],
  use: {
    baseURL: process.env.VX_BASE_URL ?? "http://localhost:5173",
    headless: true,
    ignoreHTTPSErrors: true,
    trace: "off",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});