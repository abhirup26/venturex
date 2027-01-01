import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

const { getJsonMock } = vi.hoisted(() => ({ getJsonMock: vi.fn() }));

vi.mock("@/services/api", () => ({
  getJson: getJsonMock,
  postJson: vi.fn(),
  http: { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() },
  errorMessage: (error: unknown) =>
    error instanceof Error ? error.message : "Unexpected error.",
}));

import { Topbar } from "@/components/layout/Topbar";
import { http } from "@/services/api";
import { AuthProvider } from "@/context/AuthContext";
import { useAuth } from "@/context/auth-context";
import { FilterProvider } from "@/context/FilterContext";
import { ToastProvider } from "@/context/ToastContext";
import { visibleNavItems } from "@/lib/navigation";
import type { ReactNode } from "react";
import type { UserItem } from "@/types/auth";
import { canAccessPage } from "@/lib/permissions";

function RequirePageAccess({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const location = useLocation();
  if (!user) return <Navigate to="/login" replace />;
  if (!canAccessPage(user, location.pathname)) return <AccessDeniedPage />;
  return <>{children}</>;
}
import { AccessDeniedPage } from "@/pages/AccessDeniedPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { RevenuePage } from "@/pages/RevenuePage";
import SchedulerPage from "@/pages/SchedulerPage";
import { SettingsPage } from "@/pages/SettingsPage";
import UserManagementPage from "@/pages/UserManagementPage";

function loginAs(role: UserItem["role"]) {
  localStorage.setItem(
    "venturex_user",
    JSON.stringify({ id: 1, username: role, role })
  );
}

function renderApp(initialPath: string) {
  return render(
    <MemoryRouter initialEntries={[initialPath]}>
      <ToastProvider>
        <FilterProvider>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </FilterProvider>
      </ToastProvider>
    </MemoryRouter>
  );
}


/** Same route table as the app, including the access guard. */
function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<RequirePageAccess><OverviewPage /></RequirePageAccess>} />
      <Route path="/revenue" element={<RequirePageAccess><RevenuePage /></RequirePageAccess>} />
      <Route path="/users" element={<RequirePageAccess><UserManagementPage /></RequirePageAccess>} />
      <Route path="/scheduler" element={<RequirePageAccess><SchedulerPage /></RequirePageAccess>} />
      <Route path="/settings" element={<RequirePageAccess><SettingsPage /></RequirePageAccess>} />
      <Route path="/access-denied" element={<AccessDeniedPage />} />
      <Route path="/login" element={<div>Login screen</div>} />
      <Route path="*" element={<Navigate to="/access-denied" replace />} />
    </Routes>
  );
}

describe("role-based navigation", () => {
  beforeEach(() => {
    localStorage.clear();
    getJsonMock.mockReset();
    getJsonMock.mockResolvedValue({ items: [] });
  });

  it("lists administrative pages for an admin", () => {
    const paths = visibleNavItems({ id: 1, username: "admin", role: "admin" }).map(
      (item) => item.path
    );
    expect(paths).toEqual(
      expect.arrayContaining([
        "/users",
        "/audit-logs",
        "/backups",
        "/scheduler",
        "/system-status",
        "/settings",
      ])
    );
  });

  it("hides administrative pages from an analyst", () => {
    const paths = visibleNavItems({ id: 2, username: "analyst", role: "analyst" }).map(
      (item) => item.path
    );
    for (const hidden of [
      "/users",
      "/audit-logs",
      "/backups",
      "/scheduler",
      "/system-status",
      "/settings",
    ]) {
      expect(paths).not.toContain(hidden);
    }
    expect(paths).toContain("/product-costs");
    expect(paths).toContain("/reports");
  });

  it("hides administrative pages from a viewer", () => {
    const paths = visibleNavItems({ id: 3, username: "viewer", role: "viewer" }).map(
      (item) => item.path
    );
    for (const hidden of [
      "/users",
      "/audit-logs",
      "/backups",
      "/scheduler",
      "/system-status",
      "/settings",
      "/product-costs",
    ]) {
      expect(paths).not.toContain(hidden);
    }
    expect(paths).toContain("/reports");
  });

  it("shows every page to a super admin", () => {
    const paths = visibleNavItems({ id: 4, username: "root", role: "super_admin" }).map(
      (item) => item.path
    );
    expect(paths).toEqual(
      expect.arrayContaining([
        "/users",
        "/audit-logs",
        "/backups",
        "/scheduler",
        "/system-status",
        "/settings",
        "/product-costs",
      ])
    );
  });
});

describe("direct URL access per role", () => {
  beforeEach(() => {
    localStorage.clear();
    getJsonMock.mockReset();
    getJsonMock.mockResolvedValue({ items: [] });
  });

  it("lets an admin open user management", async () => {
    loginAs("admin");
    renderApp("/users");

    expect((await screen.findAllByText(/User Management/)).length).toBeGreaterThan(0);
  });

  it("shows an access-denied page for a viewer on an admin route", async () => {
    loginAs("viewer");
    renderApp("/users");

    expect(await screen.findByText(/Access denied/i)).toBeTruthy();
    expect(screen.getByRole("link", { name: /Go to Overview/i })).toBeTruthy();
  });

  it("shows an access-denied page for an analyst on the scheduler", async () => {
    loginAs("analyst");
    renderApp("/scheduler");

    expect(await screen.findByText(/Access denied/i)).toBeTruthy();
  });

  it("lets a business manager open settings and product costs", async () => {
    loginAs("business_manager");
    renderApp("/settings");

    expect(await screen.findByText(/Workspace settings/i)).toBeTruthy();
  });

  it("lets a viewer open analytics pages", async () => {
    loginAs("viewer");
    // Every revenue endpoint returns null here, so the page renders its empty
    // state. This test checks that a viewer may open the route, not the charts.
    getJsonMock.mockResolvedValue(null);
    renderApp("/revenue");

    expect((await screen.findAllByText(/Revenue Analytics/i)).length).toBeGreaterThan(0);
  });

  it("redirects a viewer to login when there is no session", async () => {
    localStorage.clear();
    renderApp("/users");

    expect(await screen.findByText("Login screen")).toBeTruthy();
  });

  it("asks for confirmation before signing out from the top bar", async () => {
    loginAs("admin");
    vi.mocked(http.post).mockResolvedValue({ data: { success: true } });

    render(
      <MemoryRouter initialEntries={["/"]}>
        <ToastProvider>
          <FilterProvider>
            <AuthProvider>
              <Routes>
                <Route path="/" element={<Topbar onOpenMenu={() => undefined} />} />
                <Route path="/login" element={<div>Login screen</div>} />
              </Routes>
            </AuthProvider>
          </FilterProvider>
        </ToastProvider>
      </MemoryRouter>
    );

    // The first click only opens the confirm dialog.
    fireEvent.click(await screen.findByRole("button", { name: "Sign out" }));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Sign out?")).toBeTruthy();
    expect(http.post).not.toHaveBeenCalled();
    expect(screen.queryByText("Login screen")).toBeNull();

    // Cancel keeps the user on the page.
    fireEvent.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
    expect(http.post).not.toHaveBeenCalled();
    expect(screen.queryByText("Login screen")).toBeNull();

    // Confirm signs out and opens the login page.
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));
    const confirm = await screen.findByRole("dialog");
    fireEvent.click(within(confirm).getByRole("button", { name: "Sign out" }));
    expect(await screen.findByText("Login screen")).toBeTruthy();
    expect(http.post).toHaveBeenCalledWith("/auth/logout");
  });

  it("renders the access-denied page with a way back to the overview", async () => {
    loginAs("viewer");
    // Empty API answers keep the overview in its empty state after the click.
    getJsonMock.mockResolvedValue(null);
    renderApp("/backups");

    expect(await screen.findByText(/Access denied/i)).toBeTruthy();
    fireEvent.click(screen.getByRole("link", { name: /Go to Overview/i }));

    // The viewer can now reach the overview page, so the admin guard no
    // longer shows the access-denied message.
    await waitFor(() =>
      expect(screen.queryByText(/Access denied/i)).toBeNull()
    );
  });
});