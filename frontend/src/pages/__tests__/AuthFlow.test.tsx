import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const { postJsonMock, errorMessageMock, postMock, getMock } = vi.hoisted(() => ({
  postJsonMock: vi.fn(),
  errorMessageMock: vi.fn((error: unknown) =>
    error instanceof Error ? error.message : "Unexpected error."
  ),
  postMock: vi.fn(),
  getMock: vi.fn(),
}));

vi.mock("@/services/api", () => ({
  postJson: postJsonMock,
  errorMessage: errorMessageMock,
  http: { post: postMock, get: getMock },
}));

import { useEffect } from "react";
import LoginPage from "@/pages/LoginPage";
import { ProfilePopover } from "@/components/layout/ProfilePopover";
import { AuthProvider } from "@/context/AuthContext";

vi.mock("@/components/auth/LoginIntro", () => {
  return {
    LoginIntro: function MockLoginIntro({ onDone }: { onDone: () => void }) {
      useEffect(() => { onDone(); }, [onDone]);
      return (
        <div role="status" aria-live="polite" className="flex min-h-[320px] items-center justify-center">
          <span className="sr-only">VentureX intro. The sign-up form opens in a moment.</span>
        </div>
      );
    },
  };
});

// The real LoginIntro runs on real timers, so in unit tests we replace it with
// a stub that ends the intro immediately. In the app the intro plays for its
// full duration before the form appears.
function Home() {
  const location = useLocation();
  return <div>Home page {location.pathname}</div>;
}

function renderWithAuth(entry: string | { pathname: string; state?: unknown }, routes: React.ReactNode) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[entry as never]}>{routes}</MemoryRouter>
    </AuthProvider>
  );
}

describe("authentication flow", () => {
  beforeEach(() => {
    localStorage.clear();
    document.cookie = "venturex_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/";
    postJsonMock.mockReset();
    errorMessageMock.mockClear();
    postMock.mockReset();
    getMock.mockReset();
    getMock.mockResolvedValue({ data: { data: { user: null } } });

  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("logs in, stores only the display user and redirects to the requested page", async () => {
    postJsonMock.mockResolvedValue({
      user: {
        id: 1,
        username: "admin",
        role: "super_admin",
        permissions: { "analytics.write": true },
        page_access: { "/users": ["admin", "super_admin"] },
      },
    });

    renderWithAuth(
      { pathname: "/login", state: { from: "/products?search=PROD-005" } },
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/products" element={<Home />} />
      </Routes>
    );

    // The intro plays before the form. The test mocks setTimeout below so the
    // intro ends quickly without a real delay.
    await screen.findByLabelText("Username");
    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "admin" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "admin123" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() =>
      expect(postJsonMock).toHaveBeenCalledWith("/auth/login", { username: "admin", password: "admin123" })
    );
    await screen.findByText("Home page /products");
    // No token is written to JavaScript-readable storage.
    expect(localStorage.getItem("venturex_token")).toBeNull();
    const stored = JSON.parse(localStorage.getItem("venturex_user") || "{}");
    expect(stored.username).toBe("admin");
    expect(stored.role).toBe("super_admin");
    expect(stored.permissions).toEqual({ "analytics.write": true });
  });

  it("plays the intro first on every visit, then shows the sign-in form", async () => {
    renderWithAuth(
      "/login",
      <Routes>
        <Route path="/login" element={<LoginPage />} />
      </Routes>
    );

    expect(screen.queryByLabelText("Username")).toBeNull();
    await screen.findByLabelText("Username");

    expect(screen.getByLabelText("Username")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("shows the backend error when login fails", async () => {
    postJsonMock.mockRejectedValue(new Error("Invalid username or password."));

    renderWithAuth(
      "/login",
      <Routes>
        <Route path="/login" element={<LoginPage />} />
      </Routes>
    );

    await screen.findByLabelText("Username");
    fireEvent.change(screen.getByLabelText("Username"), { target: { value: "admin" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "wrong" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid username or password.");
  });

  it("signs out, clears the local user and goes to the login page", async () => {
    localStorage.setItem(
      "venturex_user",
      JSON.stringify({ username: "admin", role: "admin" })
    );
    getMock.mockResolvedValue({
      data: { data: { user: { id: 1, username: "admin", role: "admin" } } },
    });
    postMock.mockResolvedValue({ data: { success: true } });

    renderWithAuth(
      "/",
      <Routes>
        <Route path="/" element={<ProfilePopover onClose={() => undefined} />} />
        <Route path="/login" element={<div>Login screen</div>} />
      </Routes>
    );

    expect((await screen.findAllByText("admin")).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "Sign out" }));

    await screen.findByText("Login screen");
    expect(postMock).toHaveBeenCalledWith("/auth/logout");
    expect(localStorage.getItem("venturex_user")).toBeNull();
    expect(localStorage.getItem("venturex_token")).toBeNull();
  });
});
