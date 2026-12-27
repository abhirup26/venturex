import { test, expect, type Page } from "@playwright/test";
import { execFileSync } from "node:child_process";

// Visual regression tests for the redesigned VentureX pages.
//
// Stable by design:
// - animations run in reduced-motion mode and the test waits for charts to settle
// - the Inter web font is awaited before a screenshot
// - dynamic regions (reporting dates, report counts, user-imported rows) carry
//   data-visual-mask and are hidden, so data growth does not change pixels
// - mouse is parked at 0,0 and focus is cleared
// Baselines are approved screenshots from this build. Update them only after an
// intentional design change: npx playwright test -c e2e/playwright.visual.config.ts -u

const BASE = process.env.VX_BASE_URL ?? "http://localhost:5173";
const ADMIN_USER = process.env.VX_ADMIN_USERNAME ?? "admin";
const ADMIN_PASSWORD = process.env.VX_ADMIN_PASSWORD ?? "";

if (!ADMIN_PASSWORD) {
  throw new Error("Set VX_ADMIN_PASSWORD to the live admin password before running visual tests.");
}

test.describe.configure({ mode: "serial" });

function clearBuckets() {
  if (process.env.VX_SKIP_AUTH_BUCKET_RESET === "1") return;
  const pgUser = process.env.POSTGRES_USER ?? "venturex";
  const pgDb = process.env.POSTGRES_DB ?? "venturex";
  const container = process.env.VX_DB_CONTAINER ?? "venturex-db-1";
  try {
    execFileSync(
      "docker",
      [
        "exec", container, "psql", "-U", pgUser, "-d", pgDb, "-Atc",
        "DELETE FROM rate_limit_event WHERE bucket_key LIKE 'auth:%' OR bucket_key LIKE 'api:%';",
      ],
      { stdio: "pipe" }
    );
  } catch {
    // If the database cannot be reached the test will surface a real failure.
  }
}

test.beforeEach(() => {
  clearBuckets();
});

async function signIn(page: Page) {
  await page.goto(`${BASE}/login`);
  await page.waitForSelector("#login-username", { timeout: 15_000 });
  await page.fill("#login-username", ADMIN_USER);
  await page.fill("#login-password", ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 20_000 });
  await page.getByRole("button", { name: "Open user menu" }).waitFor({ timeout: 15_000 });
}

async function assertInterLoaded(page: Page) {
  const result = await page.evaluate(async () => {
    await document.fonts.ready;
    const loaded = Array.from(document.fonts).filter(
      (face) => face.family.replace(/["']/g, "") === "Inter" && face.status === "loaded"
    );
    return {
      count: loaded.length,
      check: document.fonts.check("600 16px Inter"),
      bodyFamily: getComputedStyle(document.body).fontFamily,
    };
  });
  expect(result.count).toBeGreaterThan(0);
  expect(result.check).toBe(true);
  expect(result.bodyFamily).toContain("Inter");
}

async function setTheme(page: Page, theme: "light" | "dark") {
  await page.getByRole("button", { name: theme === "dark" ? "Use dark theme" : "Use light theme" }).click();
  await page.waitForTimeout(250);
}

async function settle(page: Page) {
  await page.waitForLoadState("networkidle");
  await page
    .waitForFunction(() => !document.querySelector(".skeleton"), null, { timeout: 15_000 })
    .catch(() => undefined);
  await page.evaluate(() => document.fonts.ready);
  await page.addStyleTag({
    content: `[data-visual-mask] { visibility: hidden !important; } * { caret-color: transparent !important; }`,
  });
  // Charts animate on mount; wait for the animation to finish.
  await page.waitForTimeout(2000);
  await page.mouse.move(0, 0);
  await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
}

async function open(page: Page, path: string) {
  await page.goto(`${BASE}${path}`);
  await settle(page);
}

const DESKTOP_PAGES: Array<{ name: string; path: string; before?: (page: Page) => Promise<void> }> = [
  { name: "dashboard", path: "/" },
  { name: "revenue", path: "/revenue" },
  { name: "finance", path: "/financial" },
  { name: "reports", path: "/reports" },
  {
    name: "market-research",
    path: "/expansion",
    before: async (page) => {
      await page.getByRole("button", { name: "Import", exact: true }).click();
      await page.getByRole("heading", { name: "Market research import" }).waitFor({ timeout: 10_000 });
      await settle(page);
    },
  },
];

for (const theme of ["light", "dark"] as const) {
  test(`desktop ${theme} theme screenshots`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await signIn(page);
    if (theme === "light") await assertInterLoaded(page);
    await setTheme(page, theme);

    for (const shot of DESKTOP_PAGES) {
      await open(page, shot.path);
      if (shot.before) await shot.before(page);
      await expect(page).toHaveScreenshot(`${shot.name}-${theme}.png`);
    }
  });

  test(`mobile ${theme} theme screenshots`, async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await signIn(page);
    await setTheme(page, theme);
    await open(page, "/");
    await expect(page).toHaveScreenshot(`dashboard-${theme}-mobile.png`);
  });
}
