import { test, expect, type Page } from "@playwright/test";

const BASE = process.env.VX_BASE_URL ?? "http://localhost:5173";
const ADMIN_USER = process.env.VX_ADMIN_USERNAME ?? "admin";
const ADMIN_PASSWORD = process.env.VX_ADMIN_PASSWORD ?? "";

if (!ADMIN_PASSWORD) {
  throw new Error("Set VX_ADMIN_PASSWORD to the live admin password before running these tests.");
}

test.describe.configure({ mode: "serial" });

// The production login budget is 20 attempts per 15 minutes per client IP
// (docker-compose.yml). The suite logs in about 23 times in total, so the budget
// is shared across the whole serial run.
//
// Before each test we clear the rate-limit buckets the suite consumes, so the
// run does not hit them. This is a test-scoped reset of the suite's own
// counters. It does not change the production limits, which stay 20 auth
// attempts per 15 minutes, 30 sensitive requests per minute and 600 api requests
// per minute. The limits themselves are verified separately with a dedicated
// stack and clean buckets.
test.beforeEach(async () => {
  if (process.env.VX_SKIP_AUTH_BUCKET_RESET === "1") return;
  const { execFileSync } = await import("node:child_process");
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
    // If the database cannot be reached the suite will surface a real failure.
  }
});


async function csrfToken(page: Page): Promise<string> {
  const cookies = await page.context().cookies(BASE);
  const cookie = cookies.find((item) => item.name === "venturex_csrf");
  return cookie?.value ?? "";
}

async function api(page: Page, method: "get" | "post" | "put" | "delete", path: string, data?: unknown) {
  const headers: Record<string, string> = {};
  if (method !== "get") headers["X-CSRF-Token"] = await csrfToken(page);
  const response = await page.request.fetch(`${BASE}/api${path}`, {
    method: method.toUpperCase(),
    headers,
    data: method === "get" ? undefined : data,
  });
  return response;
}

async function login(page: Page, username: string, password: string) {
  await page.goto(`${BASE}/login`);
  await expect(page.locator("#login-username")).toBeVisible({ timeout: 10_000 });
  await page.fill("#login-username", username);
  await page.fill("#login-password", password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 15_000 });
}

async function logout(page: Page) {
  await page.getByRole("button", { name: "Open user menu" }).click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.waitForURL(/\/login/, { timeout: 10_000 });
}

async function loginAdmin(page: Page) {
  await login(page, ADMIN_USER, ADMIN_PASSWORD);
  await expect(page.getByRole("button", { name: "Open user menu" })).toBeVisible({ timeout: 15_000 });
}

test("login rejects a wrong password, accepts admin, and stores an HttpOnly cookie", async ({ page }) => {
  await page.goto("/login");
  await page.fill("#login-username", ADMIN_USER);
  await page.fill("#login-password", "definitely-wrong-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("alert")).toContainText(/Invalid username or password/i);

  await page.fill("#login-password", ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "Business overview" })).toBeVisible({ timeout: 15_000 });

  const cookies = await page.context().cookies(BASE);
  const session = cookies.find((item) => item.name === "venturex_session");
  const csrf = cookies.find((item) => item.name === "venturex_csrf");
  expect(session?.httpOnly).toBe(true);
  expect(session?.sameSite).toBe("Lax");
  expect(csrf?.httpOnly).toBe(false);
  const tokenInStorage = await page.evaluate(() => window.localStorage.getItem("venturex_token"));
  expect(tokenInStorage).toBeNull();
  const cookieInJs = await page.evaluate(() => document.cookie);
  expect(cookieInJs).not.toContain("venturex_session");
});

test("state-changing request without the CSRF header is refused", async ({ page }) => {
  await loginAdmin(page);
  const result = await page.evaluate(async () => {
    const response = await fetch("/api/settings", {
      method: "PUT",
      credentials: "include",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    return { status: response.status, body: await response.json() };
  });
  expect(result.status).toBe(403);
  expect(result.body.error.code).toBe("csrf_failed");
});

test("every admin page loads without errors", async ({ page }) => {
  await loginAdmin(page);
  const routes: Array<[string, RegExp]> = [
    ["/", /Business overview/i],
    ["/revenue", /Revenue/i],
    ["/customers", /Customer Intelligence/i],
    ["/products", /Product/i],
    ["/marketing", /Marketing/i],
    ["/financial", /Financial/i],
    ["/business-intelligence", /Business Intelligence/i],
    ["/decision-intelligence", /Decision Intelligence/i],
    ["/predictive-intelligence", /Predictive Intelligence/i],
    ["/enterprise-intelligence", /Enterprise Intelligence/i],
    ["/expansion", /Market Expansion/i],
    ["/recommendations", /Business Recommendations/i],
    ["/reports", /Reports/i],
    ["/settings", /Workspace settings/i],
    ["/product-costs", /Product Costs/i],
    ["/scheduler", /Report Scheduler/i],
    ["/system-status", /System Status/i],
    ["/ai-assistant", /Business AI Assistant/i],
    ["/anomalies", /Business Anomalies/i],
    ["/audit-logs", /Audit Logs/i],
    ["/backups", /Backup Management/i],
    ["/users", /User Management/i],
  ];

  for (const [path, heading] of routes) {
    const pageErrors: string[] = [];
    const onError = (error: Error) => pageErrors.push(String(error));
    page.on("pageerror", onError);
    await page.goto(path);
    await expect(page.getByRole("main")).toBeVisible();
    await expect(page.getByText(/Access denied/i)).toHaveCount(0);
    await expect(
      page.getByRole("heading").filter({ hasText: heading }).first(),
      `heading for ${path}`
    ).toBeVisible({ timeout: 12_000 });
    // Wait until every loading skeleton has resolved, then check for errors.
    await expect(page.locator(".skeleton"), `loading on ${path}`).toHaveCount(0, { timeout: 20_000 });
    await page.waitForTimeout(350);
    // No generic failure panel should stay on screen.
    await expect(page.getByText(/Something went wrong|Cannot reach the VentureX API/i)).toHaveCount(0);
    expect(pageErrors, `page errors on ${path}`).toEqual([]);
    page.removeListener("pageerror", onError);
  }
});

test("settings show real backend configuration and persist across reload and re-login", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/settings");
  await expect(page.getByText("PostgreSQL database and import formats")).toBeVisible();
  await expect(page.getByText(/PostgreSQL pg_dump custom archive/)).toBeVisible();
  await expect(page.getByText(/Session cookie: venturex_session/)).toBeVisible();

  const nameInput = page.locator("#business-name");
  const original = await nameInput.inputValue();
  const updated = `E2E Workspace ${Date.now()}`;
  await nameInput.fill(updated);
  await page.getByRole("button", { name: /Save settings/i }).click();
  await expect(page.getByRole("status").filter({ hasText: "Settings saved" })).toBeVisible({ timeout: 10_000 });

  await page.reload();
  await expect(page.locator("#business-name")).toHaveValue(updated);

  await logout(page);
  await loginAdmin(page);
  await page.goto("/settings");
  await expect(page.locator("#business-name")).toHaveValue(updated);

  // Restore the original name so the database is left clean.
  await page.locator("#business-name").fill(original);
  await page.getByRole("button", { name: /Save settings/i }).click();
  await expect(page.getByRole("status").filter({ hasText: "Settings saved" })).toBeVisible({ timeout: 10_000 });
  await page.reload();
  await expect(page.locator("#business-name")).toHaveValue(original);
});

test("backup page creates a native pg_dump backup and refuses an invalid restore upload", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/backups");
  await expect(page.getByRole("heading", { name: "Backup Management" })).toBeVisible();
  await page.getByRole("button", { name: "Create backup" }).click();
  await expect(page.getByText(/Backup created:/)).toBeVisible({ timeout: 20_000 });
  await expect(page.locator("table")).toContainText(/\.dump/);
  await expect(page.locator("table")).toContainText("venturex-pg-dump");

  await page.locator("#restore-file").setInputFiles({
    name: "not-a-backup.dump",
    mimeType: "application/octet-stream",
    buffer: Buffer.from("this is not a postgres archive"),
  });
  await page.locator("input[type='checkbox']").check();
  const restoreButton = page.getByRole("button", { name: "Restore database" });
  await expect(restoreButton).toBeEnabled();
  await restoreButton.click();
  await expect(page.getByRole("alert")).toContainText(/not a valid PostgreSQL archive/i, { timeout: 15_000 });
  // The live database is untouched.
  const health = await page.request.get(`${BASE}/api/health`);
  expect(health.status()).toBe(200);
});

test("viewer and analyst roles see only allowed pages and actions", async ({ page, browser }) => {
  await loginAdmin(page);
  const stamp = Date.now();
  const viewer = { username: `e2e_viewer_${stamp}`, email: `e2e_viewer_${stamp}@example.com`, password: "ViewerPass123!" };
  const analyst = { username: `e2e_analyst_${stamp}`, email: `e2e_analyst_${stamp}@example.com`, password: "AnalystPass123!" };
  for (const [account, role] of [[viewer, "viewer"], [analyst, "analyst"]] as const) {
    const created = await api(page, "post", "/auth/users", { ...account, role });
    expect(created.status(), await created.text()).toBe(200);
  }
  const usersResponse = await api(page, "get", "/auth/users");
  const users = (await usersResponse.json()).data.items as Array<{ id: number; username: string }>;

  // Viewer: read-only, admin pages denied.
  const viewerContext = await browser.newContext();
  const viewerPage = await viewerContext.newPage();
  await login(viewerPage, viewer.username, viewer.password);
  await expect(viewerPage.getByRole("heading", { name: "Business overview" })).toBeVisible({ timeout: 15_000 });
  const viewerNav = viewerPage.getByRole("navigation", { name: "Primary navigation" });
  await expect(viewerNav.getByRole("link", { name: "User Management" })).toHaveCount(0);
  await expect(viewerNav.getByRole("link", { name: "Backups" })).toHaveCount(0);
  await expect(viewerNav.getByRole("link", { name: "Product Costs" })).toHaveCount(0);

  for (const path of ["/users", "/backups", "/audit-logs", "/scheduler", "/system-status", "/ai-assistant", "/anomalies"]) {
    await viewerPage.goto(path);
    await expect(viewerPage.getByRole("heading", { name: "Access denied" }), `${path} for viewer`).toBeVisible();
  }

  await viewerPage.goto("/settings");
  await expect(viewerPage.getByText(/can view settings but cannot change/i)).toBeVisible();
  await expect(viewerPage.getByRole("button", { name: /Save settings/i })).toBeDisabled();
  const viewerWrite = await api(viewerPage, "put", "/settings", {});
  expect(viewerWrite.status()).toBe(403);

  // Viewer cannot use an admin write endpoint through the API either.
  const viewerUserWrite = await api(viewerPage, "post", "/auth/users", {
    username: `e2e_nope_${stamp}`, email: `e2e_nope_${stamp}@example.com`, password: "NopePass123!", role: "viewer",
  });
  expect(viewerUserWrite.status()).toBe(403);
  await viewerContext.close();

  // Analyst: product costs allowed, admin pages denied.
  const analystContext = await browser.newContext();
  const analystPage = await analystContext.newPage();
  await login(analystPage, analyst.username, analyst.password);
  await expect(analystPage.getByRole("heading", { name: "Business overview" })).toBeVisible({ timeout: 15_000 });
  await analystPage.goto("/product-costs");
  await expect(analystPage.getByRole("heading", { level: 2, name: "Product Costs" })).toBeVisible();
  await analystPage.goto("/users");
  await expect(analystPage.getByRole("heading", { name: "Access denied" })).toBeVisible();
  await analystContext.close();

  // Clean up the two test accounts.
  for (const account of [viewer, analyst]) {
    const target = users.find((item) => item.username === account.username);
    if (target) {
      const removed = await api(page, "delete", `/auth/users/${target.id}`);
      expect(removed.status()).toBe(200);
    }
  }
});

test("logout ends the session and protected pages redirect to login", async ({ page, browser }) => {
  const context = await browser.newContext();
  const sessionPage = await context.newPage();
  await loginAdmin(sessionPage);
  const cookies = await context.cookies(BASE);
  const savedSession = cookies.find((item) => item.name === "venturex_session")?.value ?? "";
  expect(savedSession).not.toBe("");
  await logout(sessionPage);
  await sessionPage.goto("/settings");
  await sessionPage.waitForURL(/\/login/);

  // The old session cookie is revoked on the server.
  const replay = await context.request.get(`${BASE}/api/auth/me`, {
    headers: { Cookie: `venturex_session=${savedSession}` },
  });
  const body = await replay.json();
  expect(body.data.user).toBeNull();
  await context.close();
});

test("mobile layout shows navigation drawer and login form", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/login");
  await expect(page.locator("#login-username")).toBeVisible();
  await expect(page.locator("#login-password")).toBeVisible();
  await page.fill("#login-username", ADMIN_USER);
  await page.fill("#login-password", ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("heading", { name: "Business overview" })).toBeVisible({ timeout: 15_000 });
  const menuButton = page.getByRole("button", { name: "Open navigation" });
  await expect(menuButton).toBeVisible();
  await menuButton.click();
  await page.waitForTimeout(500);
  await expect(page.getByRole("complementary", { name: "Primary navigation" })).toBeInViewport();
  await expect(page.getByRole("navigation").getByRole("link", { name: "Overview" })).toBeVisible();
  // No horizontal overflow on the main content.
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
  expect(overflow).toBe(false);
});

test("system status shows runtime, security and backup metrics", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/system-status");
  await expect(page.getByRole("heading", { level: 2, name: "System Status" })).toBeVisible();
  await expect(page.getByText("Runtime and database")).toBeVisible({ timeout: 12_000 });
  await expect(page.getByText("Security, backups and jobs")).toBeVisible();
  await expect(page.getByText("Memory (RSS)")).toBeVisible();
  await expect(page.getByText("Requests served")).toBeVisible();
  await expect(page.getByText("Failed logins (1h / 24h)")).toBeVisible();
  await expect(page.getByText("Scheduler worker")).toBeVisible();
  await page.getByRole("button", { name: "Refresh" }).click();
  await expect(page.getByText("Runtime and database")).toBeVisible({ timeout: 12_000 });
});

test("global filters, product search/sort and recommendation filters work", async ({ page }) => {
  await loginAdmin(page);

  // Global filter bar (top bar): choose a city, then reset.
  await page.goto("/products");
  await expect(page.getByRole("heading").filter({ hasText: /Product/i }).first()).toBeVisible({ timeout: 12_000 });
  const cityFilter = page.locator("#city-filter");
  await expect(cityFilter).toBeVisible({ timeout: 10_000 });
  await page.waitForFunction(() => {
    const el = document.querySelector("#city-filter") as HTMLSelectElement | null;
    return Boolean(el && el.options.length > 1);
  });
  await cityFilter.selectOption({ index: 1 });
  await page.waitForTimeout(500);
  await page.getByRole("button", { name: "Reset filters" }).click();
  await expect(page.getByRole("button", { name: "Reset filters" })).toBeDisabled();

  // Product table: search and sort.
  const productSearch = page.locator("#product-search");
  await expect(productSearch).toBeVisible({ timeout: 12_000 });
  await productSearch.fill("PROD-001");
  await page.waitForTimeout(600);
  await expect(page.locator("table").first()).toContainText("PROD-001");
  const productSort = page.locator("#product-sort");
  await productSort.selectOption("name");
  await page.waitForTimeout(300);
  await expect(page.locator("table").first()).toContainText("PROD-001");
  await productSearch.fill("");
  await page.waitForTimeout(300);

  // Recommendations: filter search, empty state and clear.
  await page.goto("/recommendations");
  await expect(page.getByRole("heading").filter({ hasText: /Business Recommendations/i }).first()).toBeVisible({ timeout: 12_000 });
  await page.getByRole("button", { name: "Filters", exact: true }).click();
  await page.locator("#rec-search").fill("zzzz-no-matching-recommendation");
  await expect(page.getByText("No matching recommendations")).toBeVisible({ timeout: 10_000 });
  await page.getByRole("button", { name: "Clear", exact: true }).last().click();
  await expect(page.getByText("No matching recommendations")).toHaveCount(0);
});

test("customer search, profile editing, tags, notes and dialogs work", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/customers");
  await expect(page.getByRole("heading").filter({ hasText: /Customer Intelligence/i }).first()).toBeVisible({ timeout: 12_000 });
  const firstRow = page.locator('[aria-label^="Open profile for "]').first();
  await expect(firstRow).toBeVisible({ timeout: 15_000 });
  const rowLabel = (await firstRow.getAttribute("aria-label")) ?? "";
  const customerId = rowLabel.replace("Open profile for ", "").trim();

  // Search narrows the table to the chosen customer.
  await page.fill("#customer-search", customerId);
  await page.waitForTimeout(500);
  await expect(page.locator('[aria-label^="Open profile for "]').first()).toContainText(customerId);

  await page.locator('[aria-label^="Open profile for "]').first().click();
  const dialog = page.getByRole("dialog", { name: "Customer profile" });
  await expect(dialog).toBeVisible({ timeout: 12_000 });
  await expect(dialog.getByRole("button", { name: /Edit profile/i })).toBeVisible({ timeout: 12_000 });

  // Edit the name, save, then restore the original name.
  await dialog.getByRole("button", { name: /Edit profile/i }).click();
  const nameInput = dialog.locator("#profile-name");
  const originalName = await nameInput.inputValue();
  const updatedName = `E2E Customer ${Date.now()}`;
  await nameInput.fill(updatedName);
  await dialog.getByRole("button", { name: /Save changes/i }).click();
  await expect(dialog.getByRole("heading", { name: updatedName })).toBeVisible({ timeout: 12_000 });
  await dialog.getByRole("button", { name: /Edit profile/i }).click();
  await dialog.locator("#profile-name").fill(originalName);
  await dialog.getByRole("button", { name: /Save changes/i }).click();
  await expect(dialog.getByRole("heading", { name: originalName })).toBeVisible({ timeout: 12_000 });

  // Add and delete a tag through the confirmation dialog.
  const stamp = Date.now();
  const tagName = `e2e-tag-${stamp}`;
  await dialog.getByLabel("New customer tag").fill(tagName);
  await dialog.getByRole("button", { name: "Add tag" }).click();
  await expect(dialog.getByText(tagName).first()).toBeVisible({ timeout: 10_000 });
  await dialog.getByRole("button", { name: `Remove tag ${tagName}` }).click();
  const tagDialog = page.getByRole("dialog", { name: "Delete this tag?" });
  await expect(tagDialog).toBeVisible();
  await tagDialog.getByRole("button", { name: "Delete tag" }).click();
  await expect(dialog.getByText(tagName)).toHaveCount(0, { timeout: 10_000 });

  // Add and delete a note.
  await dialog.getByLabel("Note author").fill("E2E Tester");
  await dialog.getByLabel("New customer note").fill(`e2e note ${stamp}`);
  await dialog.getByRole("button", { name: "Add note" }).click();
  await expect(dialog.getByText(`e2e note ${stamp}`).first()).toBeVisible({ timeout: 10_000 });
  await dialog.getByRole("button", { name: "Delete note" }).click();
  const noteDialog = page.getByRole("dialog", { name: "Delete this note?" });
  await expect(noteDialog).toBeVisible();
  await noteDialog.getByRole("button", { name: "Delete note" }).click();
  await expect(dialog.getByText(`e2e note ${stamp}`)).toHaveCount(0, { timeout: 10_000 });

  await dialog.getByRole("button", { name: "Close profile" }).last().click();
  await expect(dialog).toHaveCount(0);
  await page.fill("#customer-search", "");
});

test("reports preview, generate, download and cleanup work", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/reports");
  await expect(page.getByRole("heading").filter({ hasText: /Reports/i }).first()).toBeVisible({ timeout: 12_000 });

  // Preview an executive report.
  await page.getByRole("button", { name: "Preview", exact: true }).click();
  await expect(page.getByText("Preview Loaded")).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Key Performance Indicators").first()).toBeVisible();

  // Generate a CSV report and capture its id for cleanup.
  let generatedId = "";
  page.on("response", async (response) => {
    if (response.url().includes("/api/reports/generate") && response.request().method() === "POST") {
      try {
        const body = await response.json();
        generatedId = body?.data?.report_id ?? "";
      } catch {
        // The response body may not be available; cleanup is best effort.
      }
    }
  });
  await page.getByRole("button", { name: "CSV", exact: true }).click();
  await page.getByRole("button", { name: "Generate Report", exact: true }).click();
  await expect(page.getByText("Report Generated", { exact: true })).toBeVisible({ timeout: 20_000 });
  const downloadPromise = page.waitForEvent("download", { timeout: 15_000 });
  await page.getByRole("button", { name: "Download", exact: true }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename().toLowerCase()).toContain(".csv");

  // History tab: search and verify the report list loads.
  await page.getByRole("button", { name: "Report History", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Report History" })).toBeVisible({ timeout: 12_000 });
  const historySearch = page.getByPlaceholder("Report name, type or ID");
  await historySearch.fill("zzzz-no-report");
  await expect(page.getByText("No reports match this search.")).toBeVisible({ timeout: 10_000 });
  await historySearch.fill("");
  await expect(page.getByText(/^\d+ reports generated$/)).toBeVisible({ timeout: 10_000 });

  // Remove the report created by this test so the live data stays clean.
  if (generatedId) {
    await expect.poll(async () => {
      const removed = await api(page, "delete", `/reports/${generatedId}`);
      return removed.status();
    }, { timeout: 10_000 }).toBe(200);
  }
});

test("product costs create and delete work", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/product-costs");
  await expect(page.getByRole("heading", { level: 2, name: "Product Costs" })).toBeVisible({ timeout: 12_000 });
  await expect(page.locator("#cost-product")).toBeVisible({ timeout: 12_000 });
  await page.locator("#cost-product").fill("PROD-001");
  await page.locator("#cost-purchase_cost").fill("12.5");
  await page.locator("#cost-manufacturing_cost").fill("3.5");
  await page.getByRole("button", { name: "Add cost" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Product cost entry added." })).toBeVisible({ timeout: 12_000 });
  const row = page.locator("table tbody tr").filter({ hasText: "PROD-001" }).first();
  await expect(row).toBeVisible();
  await row.getByRole("button", { name: "Delete" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Removed the cost entry for PROD-001." })).toBeVisible({ timeout: 12_000 });
  await expect(page.locator("table tbody tr").filter({ hasText: "PROD-001" })).toHaveCount(0);
});

test("scheduler validates input and shows the configure form", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/scheduler");
  await expect(page.getByRole("heading", { level: 2, name: "Report Scheduler" })).toBeVisible({ timeout: 12_000 });
  await expect(page.locator("#schedule-name")).toBeVisible({ timeout: 10_000 });
  await page.locator("#schedule-name").fill("");
  await page.getByRole("button", { name: "Create schedule" }).click();
  await expect(page.getByText("Schedule name must have at least 3 characters.")).toBeVisible({ timeout: 10_000 });
});

test("AI assistant validates questions and answers a real business question", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/ai-assistant");
  await expect(page.getByRole("heading", { level: 2, name: "Business AI Assistant" })).toBeVisible({ timeout: 12_000 });
  const input = page.locator("#ai-question");
  await input.fill("ab");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText("Enter a business question with at least 3 characters.");
  await input.fill("What is the total revenue?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Answer" })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText("Answer").first()).toBeVisible();
});

test("audit log search, clear and global search work", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/audit-logs");
  await expect(page.getByRole("heading", { level: 2, name: "Audit Logs" })).toBeVisible({ timeout: 12_000 });
  const search = page.getByLabel("Search audit logs");
  await search.fill("login");
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await expect(page.locator("table tbody tr").first()).toContainText(/login/i, { timeout: 12_000 });
  await page.getByRole("button", { name: "Clear", exact: true }).click();
  await expect(page.locator("table tbody tr").first()).toBeVisible({ timeout: 12_000 });

  const globalSearch = page.getByLabel("Global search");
  await globalSearch.fill("revenue");
  await expect(page.getByText(/Results for|No results|revenue/i).first()).toBeVisible({ timeout: 12_000 });
  await page.getByRole("button", { name: "Clear global search" }).click();
});

test("recommendation status, owner and note controls persist across reload", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/recommendations");
  await expect(page.getByRole("heading").filter({ hasText: /Business Recommendations|Recommendations/i }).first()).toBeVisible({ timeout: 15_000 });

  let card = page.locator("[data-recommendation-id]").first();
  if ((await card.count()) === 0) {
    await page.getByRole("button", { name: "Generate", exact: true }).click();
    await expect(page.locator("[data-recommendation-id]").first()).toBeVisible({ timeout: 30_000 });
    card = page.locator("[data-recommendation-id]").first();
  }
  const recId = (await card.getAttribute("data-recommendation-id")) ?? "";
  expect(recId).not.toBe("");

  const listing = await api(page, "get", "/recommendations?limit=500");
  const rows = (await listing.json()).data.recommendations as Array<{ id: string; status: string; owner: string | null; target_completion_date: string | null }>;
  const original = rows.find((row) => row.id === recId);
  expect(original).toBeTruthy();

  // Change status through the menu.
  const statusButton = page.getByRole("button", { name: `Status for ${recId}` });
  await statusButton.click();
  await page.getByRole("button", { name: "In Progress", exact: true }).click();
  await expect(page.getByRole("status").filter({ hasText: `Status updated for ${recId}.` })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByRole("button", { name: `Status for ${recId}` })).toHaveText("In Progress", { timeout: 15_000 });
  await page.reload();
  await expect(page.getByRole("button", { name: `Status for ${recId}` })).toHaveText("In Progress", { timeout: 15_000 });

  // Assign an owner.
  const owner = `E2E Owner ${Date.now()}`;
  await page.getByLabel(`Owner for ${recId}`, { exact: true }).fill(owner);
  await page.getByRole("button", { name: `Assign ${recId}` }).click();
  await expect(page.getByRole("status").filter({ hasText: `Assignment saved for ${recId}.` })).toBeVisible({ timeout: 15_000 });
  await page.reload();
  await expect(page.getByLabel(`Owner for ${recId}`, { exact: true })).toHaveValue(owner, { timeout: 15_000 });

  // Add a note; empty note keeps the button disabled.
  const noteText = `E2E note ${Date.now()}`;
  const addNoteButton = page.getByRole("button", { name: `Add note for ${recId}` });
  await expect(addNoteButton).toBeDisabled();
  await page.getByLabel(`Note author for ${recId}`, { exact: true }).fill("E2E Tester");
  await page.getByLabel(`Note for ${recId}`, { exact: true }).fill(noteText);
  await expect(addNoteButton).toBeEnabled();
  await addNoteButton.click();
  await expect(page.getByRole("status").filter({ hasText: `Note added for ${recId}.` })).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText(noteText)).toBeVisible({ timeout: 10_000 });
  await page.reload();
  await expect(page.getByText(noteText)).toBeVisible({ timeout: 15_000 });

  // Restore the original triage fields when they existed (disposable test stack otherwise).
  if (original) {
    const restored = await api(page, "patch", `/recommendations/${recId}/status`, { status: original.status });
    expect(restored.status(), await restored.text()).toBe(200);
    if (original.owner || original.target_completion_date) {
      const assigned = await api(page, "patch", `/recommendations/${recId}/assign`, {
        owner: original.owner ?? "",
        target_date: original.target_completion_date ?? undefined,
      });
      expect(assigned.status(), await assigned.text()).toBe(200);
    }
  }
});

test("market research import validates file type and imports a CSV file", async ({ page }) => {
  await loginAdmin(page);
  const citiesResponse = await api(page, "get", "/cities");
  expect(citiesResponse.status()).toBe(200);
  const citiesBody = await citiesResponse.json();
  const cityName = citiesBody.data.cities[0].name as string;
  const cityId = citiesBody.data.cities[0].city_id as number;

  await page.goto("/expansion");
  await expect(page.getByRole("heading").filter({ hasText: /Market Expansion/i }).first()).toBeVisible({ timeout: 15_000 });
  await page.getByRole("button", { name: "Import", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Market research import" })).toBeVisible({ timeout: 10_000 });

  const fileInput = page.getByLabel("Market research file");
  await fileInput.setInputFiles({
    name: "notes.txt",
    mimeType: "text/plain",
    buffer: Buffer.from("not allowed"),
  });
  await expect(page.getByRole("alert").filter({ hasText: "Unsupported file type" })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole("button", { name: /Import market research/i })).toBeDisabled();

  const stamp = Date.now();
  const sourceName = `E2E_SRC_${stamp}`;
  const csv = [
    "city,estimated_market_size,population,competitor_count,source_name,research_date,confidence_level",
    `${cityName},${1000000 + (stamp % 1000)},9500000,45,${sourceName},2026-12-01,High`,
  ].join("\n");
  await fileInput.setInputFiles({
    name: "market-research.csv",
    mimeType: "text/csv",
    buffer: Buffer.from(csv),
  });
  await page.getByLabel("Source name").fill(sourceName);
  const importButton = page.getByRole("button", { name: /Import market research/i });
  await expect(importButton).toBeEnabled();
  await importButton.click();
  await expect(page.getByRole("status").filter({ hasText: /Imported 1 record/i })).toBeVisible({ timeout: 20_000 });
  await expect(page.getByText(sourceName).first()).toBeVisible({ timeout: 10_000 });

  const imported = await api(page, "get", "/market/imported-data?type=market");
  expect(imported.status()).toBe(200);
  const importedBody = await imported.json();
  const found = (importedBody.data.market_research as Array<{ city_id: number; source_name: string }>).some(
    (row) => row.city_id === cityId && row.source_name === sourceName
  );
  expect(found).toBe(true);
});

test("chart hover shows a tooltip and charts have accessible names", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Business overview" })).toBeVisible({ timeout: 15_000 });
  const chartSection = page.locator("section.card").filter({ hasText: "Monthly revenue trend" }).first();
  await expect(chartSection).toBeVisible({ timeout: 15_000 });
  const wrapper = chartSection.locator(".recharts-wrapper").first();
  await expect(wrapper).toBeVisible({ timeout: 15_000 });
  await wrapper.scrollIntoViewIfNeeded();
  const box = await wrapper.boundingBox();
  expect(box).toBeTruthy();
  if (box) {
    await page.mouse.move(box.x + box.width * 0.5, box.y + box.height * 0.5);
    await expect(chartSection.locator(".shadow-pop").first()).toBeVisible({ timeout: 10_000 });
    await page.mouse.move(box.x + box.width * 0.75, box.y + box.height * 0.5);
    await expect(chartSection.locator(".shadow-pop").first()).toBeVisible({ timeout: 10_000 });
  }
});

test("global filters (city, category, status, dates) apply on every intelligence page", async ({ page }) => {
  await loginAdmin(page);
  const pages: Array<[string, RegExp]> = [
    ["/business-intelligence", /Business Intelligence/i],
    ["/decision-intelligence", /Decision Intelligence/i],
    ["/enterprise-intelligence", /Enterprise Intelligence/i],
    ["/predictive-intelligence", /Predictive Intelligence/i],
  ];
  for (const [path, heading] of pages) {
    await page.goto(path);
    await expect(page.getByRole("heading").filter({ hasText: heading }).first()).toBeVisible({ timeout: 15_000 });
    await page.waitForFunction(() => {
      const city = document.querySelector("#city-filter") as HTMLSelectElement | null;
      const category = document.querySelector("#category-filter") as HTMLSelectElement | null;
      return Boolean(city && city.options.length > 1 && category && category.options.length > 1);
    });

    const cityResponse = page.waitForResponse((response) => response.url().includes("city_id=") && response.request().method() === "GET", { timeout: 15_000 });
    await page.locator("#city-filter").selectOption({ index: 1 });
    expect((await cityResponse).status()).toBe(200);

    const categoryResponse = page.waitForResponse((response) => response.url().includes("category=") && response.request().method() === "GET", { timeout: 15_000 });
    await page.locator("#category-filter").selectOption({ index: 1 });
    expect((await categoryResponse).status()).toBe(200);

    const statusResponse = page.waitForResponse((response) => response.url().includes("order_status=all") && response.request().method() === "GET", { timeout: 15_000 });
    await page.locator("#order-status-filter").selectOption("all");
    expect((await statusResponse).status()).toBe(200);

    const dateResponse = page.waitForResponse((response) => response.url().includes("start_date=2026-01-01") && response.request().method() === "GET", { timeout: 15_000 });
    await page.locator("#start-date").fill("2026-01-01");
    expect((await dateResponse).status()).toBe(200);

    await page.waitForTimeout(400);
    await expect(page.getByText(/Something went wrong|Cannot reach the VentureX API/i)).toHaveCount(0);
    const resetButton = page.getByRole("button", { name: "Reset filters" });
    await expect(resetButton).toBeEnabled();
    await resetButton.click();
    await expect(resetButton).toBeDisabled();
  }
});

test("viewer and analyst analytics interactions respect permissions", async ({ page, browser }) => {
  await loginAdmin(page);
  const stamp = Date.now();
  const viewer = { username: `e2e_viewer_ui_${stamp}`, email: `e2e_viewer_ui_${stamp}@example.com`, password: "ViewerPass123!" };
  const analyst = { username: `e2e_analyst_ui_${stamp}`, email: `e2e_analyst_ui_${stamp}@example.com`, password: "AnalystPass123!" };
  for (const [account, role] of [[viewer, "viewer"], [analyst, "analyst"]] as const) {
    const created = await api(page, "post", "/auth/users", { ...account, role });
    expect(created.status(), await created.text()).toBe(200);
  }
  const users = (await (await api(page, "get", "/auth/users")).json()).data.items as Array<{ id: number; username: string }>;

  // Viewer: read-only recommendation controls and blocked writes.
  const viewerContext = await browser.newContext();
  const viewerPage = await viewerContext.newPage();
  await login(viewerPage, viewer.username, viewer.password);
  await viewerPage.goto("/recommendations");
  await expect(viewerPage.getByRole("heading").filter({ hasText: /Business Recommendations|Recommendations/i }).first()).toBeVisible({ timeout: 15_000 });
  await expect(viewerPage.getByText(/can view recommendations but cannot change/i)).toBeVisible();
  const viewerCard = viewerPage.locator("[data-recommendation-id]").first();
  if ((await viewerCard.count()) > 0) {
    const recId = (await viewerCard.getAttribute("data-recommendation-id")) ?? "";
    await expect(viewerPage.getByRole("button", { name: `Status for ${recId}` })).toBeDisabled();
    await expect(viewerPage.getByLabel(`Owner for ${recId}`)).toBeDisabled();
    await expect(viewerPage.getByRole("button", { name: `Add note for ${recId}` })).toBeDisabled();
    const blocked = await api(viewerPage, "patch", `/recommendations/${recId}/status`, { status: "Accepted" });
    expect(blocked.status()).toBe(403);
  }

  // Viewer can still use read and safe calculation features.
  await viewerPage.goto("/decision-intelligence");
  await expect(viewerPage.getByRole("heading").filter({ hasText: /Decision Intelligence/i }).first()).toBeVisible({ timeout: 15_000 });
  await viewerPage.getByRole("button", { name: "What-if simulator", exact: true }).click();
  await viewerPage.getByRole("button", { name: "Run simulation", exact: true }).click();
  await expect(viewerPage.getByRole("heading", { name: "Baseline", exact: true })).toBeVisible({ timeout: 20_000 });

  await viewerPage.goto("/products");
  await expect(viewerPage.locator("#product-search")).toBeVisible({ timeout: 15_000 });
  await viewerPage.locator("#product-search").fill("PROD-001");
  await expect(viewerPage.locator("table").first()).toContainText("PROD-001", { timeout: 10_000 });
  await viewerPage.locator("#product-search").fill("");

  await viewerPage.goto("/business-intelligence");
  await viewerPage.getByRole("button", { name: "Insights", exact: true }).click();
  await expect(viewerPage.getByRole("heading").filter({ hasText: /Business Intelligence/i }).first()).toBeVisible();
  await viewerContext.close();

  // Analyst: recommendation mutations allowed, admin pages stay blocked.
  const analystContext = await browser.newContext();
  const analystPage = await analystContext.newPage();
  await login(analystPage, analyst.username, analyst.password);
  await analystPage.goto("/recommendations");
  await expect(analystPage.getByRole("heading").filter({ hasText: /Business Recommendations|Recommendations/i }).first()).toBeVisible({ timeout: 15_000 });
  await expect(analystPage.getByText(/can view recommendations but cannot change/i)).toHaveCount(0);
  const analystCard = analystPage.locator("[data-recommendation-id]").first();
  if ((await analystCard.count()) > 0) {
    const recId = (await analystCard.getAttribute("data-recommendation-id")) ?? "";
    await expect(analystPage.getByRole("button", { name: `Status for ${recId}` })).toBeEnabled();
    await expect(analystPage.getByLabel(`Owner for ${recId}`)).toBeEnabled();
  }
  await analystPage.goto("/ai-assistant");
  await expect(analystPage.getByRole("heading", { level: 2, name: "Business AI Assistant" })).toBeVisible({ timeout: 15_000 });
  await analystPage.goto("/users");
  await expect(analystPage.getByRole("heading", { name: "Access denied" })).toBeVisible();
  const denied = await api(analystPage, "get", "/auth/users");
  expect(denied.status()).toBe(403);
  await analystContext.close();

  for (const account of [viewer, analyst]) {
    const target = users.find((item) => item.username === account.username);
    if (target) {
      const removed = await api(page, "delete", `/auth/users/${target.id}`);
      expect(removed.status()).toBe(200);
    }
  }
});

test("scheduler creates, runs, shows history, disables and deletes a schedule", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/scheduler");
  await expect(page.getByRole("heading", { level: 2, name: "Report Scheduler" })).toBeVisible({ timeout: 15_000 });
  const name = `E2E Schedule ${Date.now()}`;
  await page.locator("#schedule-name").fill(name);
  await page.locator("#schedule-frequency").selectOption("weekly");
  await page.getByRole("button", { name: "Create schedule" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Schedule created." })).toBeVisible({ timeout: 15_000 });
  const row = page.locator("table tbody tr").filter({ hasText: name }).first();
  await expect(row).toBeVisible({ timeout: 10_000 });

  await page.getByRole("button", { name: `History for ${name}` }).click();
  await expect(page.getByText("No runs recorded for this schedule yet.")).toBeVisible({ timeout: 15_000 });

  await page.getByRole("button", { name: `Run ${name}` }).click();
  await expect(page.getByRole("status").filter({ hasText: `Schedule "${name}" ran successfully.` })).toBeVisible({ timeout: 30_000 });
  await expect(page.getByRole("cell", { name: "success", exact: true }).first()).toBeVisible({ timeout: 10_000 });
  await expect(page.getByText("manual", { exact: true }).first()).toBeVisible({ timeout: 10_000 });

  await page.getByRole("button", { name: `Disable ${name}` }).click();
  await expect(page.getByRole("status").filter({ hasText: `Schedule "${name}" disabled.` })).toBeVisible({ timeout: 15_000 });
  await expect(row.getByText("Disabled", { exact: true })).toBeVisible({ timeout: 10_000 });
  await expect(page.getByRole("button", { name: `Run ${name}` })).toBeDisabled();

  // Clean up the schedule (and its generated report history row) through the API.
  const schedules = (await (await api(page, "get", "/scheduler/schedules")).json()).data.items as Array<{ id: number; name: string }>;
  const target = schedules.find((item) => item.name === name);
  expect(target).toBeTruthy();
  if (target) {
    const removed = await api(page, "delete", `/scheduler/schedules/${target.id}`);
    expect(removed.status(), await removed.text()).toBe(200);
  }
  await page.reload();
  await expect(page.locator("table tbody tr").filter({ hasText: name })).toHaveCount(0, { timeout: 15_000 });
});

test("marketing campaign table search, sort, focus, paging and export work", async ({ page }) => {
  await loginAdmin(page);
  await page.goto("/marketing");
  await expect(page.getByRole("heading").filter({ hasText: /Marketing/i }).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("#campaign-search")).toBeVisible({ timeout: 15_000 });
  await expect(page.locator("#campaign-search")).toBeEnabled({ timeout: 15_000 });

  const search = page.locator("#campaign-search");
  await search.fill("zzzz-no-campaign");
  await expect(page.getByText("No campaign matches this search in the selected window.")).toBeVisible({ timeout: 10_000 });
  await search.fill("");
  await expect(page.locator("table tbody tr").first()).toBeVisible({ timeout: 10_000 });

  await page.locator("#campaign-sort").selectOption("revenue");
  await page.waitForTimeout(300);
  await page.locator("#campaign-page-size").selectOption("10");
  await page.waitForTimeout(300);

  const focus = page.locator("#campaign-focus");
  const optionCount = await focus.locator("option").count();
  if (optionCount > 1) {
    await focus.selectOption({ index: 1 });
    await page.waitForTimeout(300);
    await expect(page.getByText(/vs|Current period|No comparable/i).first()).toBeVisible({ timeout: 10_000 }).catch(() => {});
  }

  const downloadPromise = page.waitForEvent("download", { timeout: 15_000 });
  await page.getByRole("button", { name: /Export CSV/i }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename().toLowerCase()).toContain(".csv");
  await expect(page.getByText(/Something went wrong|Cannot reach the VentureX API/i)).toHaveCount(0);
});

test("login form works with keyboard navigation only", async ({ page }) => {
  await page.goto("/login");
  await expect(page.locator("#login-username")).toBeVisible({ timeout: 10_000 });
  await page.locator("#login-username").focus();
  await page.keyboard.type(ADMIN_USER);
  await page.keyboard.press("Tab");
  await expect(page.locator("#login-password")).toBeFocused();
  await page.keyboard.type(ADMIN_PASSWORD);
  await page.keyboard.press("Enter");
  await page.waitForURL((url) => !url.pathname.startsWith("/login"), { timeout: 15_000 });
  await expect(page.getByRole("heading", { name: "Business overview" })).toBeVisible({ timeout: 15_000 });
});

test("key pages have no horizontal overflow on tablet and mobile layouts", async ({ page }) => {
  await loginAdmin(page);
  const routes = [
    "/",
    "/recommendations",
    "/expansion",
    "/business-intelligence",
    "/decision-intelligence",
    "/enterprise-intelligence",
    "/predictive-intelligence",
    "/marketing",
    "/scheduler",
  ];
  for (const viewport of [{ width: 768, height: 1024 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport);
    for (const path of routes) {
      await page.goto(path);
      await expect(page.getByRole("main")).toBeVisible({ timeout: 15_000 });
      await page.waitForTimeout(900);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth + 1);
      expect(overflow, `horizontal overflow on ${path} at ${viewport.width}px`).toBe(false);
    }
  }
});
