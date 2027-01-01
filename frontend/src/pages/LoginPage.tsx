import { useCallback, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { ChartNoAxesCombined, Loader2, LogIn, ShieldCheck } from "lucide-react";

import { errorMessage, postJson } from "@/services/api";
import { useAuth } from "@/context/auth-context";
import { ThemeSwitcher } from "@/components/layout/ThemeSwitcher";
import { LoginIntro } from "@/components/auth/LoginIntro";
import { consumeStartupLoginSkip, shouldShowIntro } from "@/lib/intro";
import type { UserItem } from "@/types/auth";

interface LoginResponse {
  user: UserItem;
}

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, signIn } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  // Play the intro before the sign-in form on every visit. The app-open intro
  // already played when the site just loaded, so that one is not repeated.
  const [showIntro, setShowIntro] = useState(() => {
    const skip = consumeStartupLoginSkip();
    return shouldShowIntro() && !skip;
  });
  const finishIntro = useCallback(() => setShowIntro(false), []);

  const from = (location.state as { from?: string } | null)?.from || "/";

  if (user) {
    return <Navigate to={from} replace />;
  }

  if (showIntro) {
    return <LoginIntro onDone={finishIntro} />;
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!username.trim() || !password) {
      setError("Enter your username and password.");
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      const data = await postJson<LoginResponse>("/auth/login", {
        username: username.trim(),
        password,
      });
      // The session token is stored by the browser in an HttpOnly cookie.
      signIn(data.user);
      navigate(from, { replace: true });
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="page-enter relative flex min-h-screen bg-canvas dark:bg-canvas-dark">
      {/* Decorative brand panel: hidden on small screens so login stays simple. */}
      <div className="relative hidden w-1/2 flex-col justify-between overflow-hidden bg-[#101827] p-12 text-white lg:flex">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-40"
          style={{
            backgroundImage:
              "radial-gradient(circle at 18% 12%, rgba(99, 102, 241, 0.38), transparent 48%), radial-gradient(circle at 85% 88%, rgba(165, 180, 252, 0.16), transparent 42%)",
          }}
        />
        <div className="relative flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-[#6366f1] text-white shadow-lg shadow-indigo-950/40">
            <ChartNoAxesCombined size={21} strokeWidth={2.2} />
          </span>
          <span className="text-lg font-semibold tracking-tight">VentureX</span>
        </div>

        <div className="relative max-w-md">
          <p className="text-2xs font-semibold uppercase tracking-[0.16em] text-[#a5b4fc]">
            Business Growth &amp; Market Intelligence
          </p>
          <h1 className="mt-4 text-4xl font-semibold leading-tight tracking-tight">
            Decisions, backed by evidence.
          </h1>
          <p className="mt-4 text-sm leading-relaxed text-slate-300">
            Revenue, customers and forecast intelligence in one workspace. Sign in to
            open your dashboards.
          </p>
        </div>

        <div className="relative flex items-center gap-2 text-xs text-slate-400">
          <ShieldCheck size={15} className="text-blue-400" />
          <span>Sessions are encrypted and protected by CSRF and rate limiting.</span>
        </div>
      </div>

      {/* Form column */}
      <div className="flex w-full items-center justify-center px-4 py-10 sm:px-12 lg:w-1/2">
        <div className="w-full max-w-md">
          <div className="mb-8 flex items-center justify-between">
            <div className="flex items-center gap-3 lg:hidden">
              <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-600 text-white">
                <ChartNoAxesCombined size={20} strokeWidth={2.2} />
              </span>
              <span className="text-lg font-semibold tracking-tight text-ink-900 dark:text-ink-50">
                VentureX
              </span>
            </div>
            <div className="ml-auto lg:ml-0">
              <ThemeSwitcher />
            </div>
          </div>

          <div className="card p-7 sm:p-8">
            <h2 className="text-2xl font-semibold tracking-tight text-ink-900 dark:text-ink-50">
              Sign in
            </h2>
            <p className="mt-1 text-sm leading-relaxed text-slate-500 dark:text-slate-400">
              Use your VentureX workspace account to open the dashboards.
            </p>

            <form onSubmit={submit} className="mt-6 space-y-4" noValidate>
              <div>
                <label htmlFor="login-username" className="text-xs font-medium text-slate-600 dark:text-slate-300">
                  Username
                </label>
                <input
                  id="login-username"
                  name="username"
                  autoComplete="username"
                  className="input-field mt-1.5"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                  aria-label="Username"
                  placeholder="Username"
                />
              </div>
              <div>
                <label htmlFor="login-password" className="text-xs font-medium text-slate-600 dark:text-slate-300">
                  Password
                </label>
                <input
                  id="login-password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  className="input-field mt-1.5"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  aria-label="Password"
                  placeholder="Password"
                />
              </div>

              {error && (
                <p
                  role="alert"
                  className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300"
                >
                  {error}
                </p>
              )}

              <button
                className="btn-primary w-full disabled:opacity-60"
                type="submit"
                disabled={submitting}
              >
                {submitting ? <Loader2 size={15} className="animate-spin" /> : <LogIn size={15} />}
                {submitting ? "Signing in…" : "Sign in"}
              </button>
            </form>
          </div>

          <p className="mt-5 text-center text-2xs leading-relaxed text-slate-400 dark:text-slate-500">
            Account login is enforced by the VentureX backend.
          </p>
        </div>
      </div>
    </div>
  );
}