import { useCallback, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";

import { errorMessage, postJson } from "@/services/api";
import { useAuth } from "@/context/auth-context";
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
  const [showPassword, setShowPassword] = useState(false);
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
    <div className="login-page">
      <div className="login-bg" aria-hidden="true">
        <div className="login-grid" />
        <div className="login-glow login-glow-one" />
        <div className="login-glow login-glow-two" />
      </div>

      <main className="login-layout">
        {/* Brand section */}
        <section className="login-brand">
          <div className="login-brand-top">
            <div className="login-logo-icon">
              <svg viewBox="0 0 40 40" fill="none" aria-hidden="true">
                <path d="M5 32V23H11V32H5Z" fill="#42A5FF" />
                <path d="M16 32V15H22V32H16Z" fill="#39C7FF" />
                <path d="M27 32V7H33V32H27Z" fill="#5BE8F5" />
                <path
                  d="M5 18L14 12L21 16L34 5"
                  stroke="white"
                  strokeWidth="2"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                <circle cx="34" cy="5" r="2.3" fill="white" />
              </svg>
            </div>

            <div>
              <div className="login-brand-name">
                <span className="login-brand-venture">VENTURE</span>
                <span className="login-brand-x">X</span>
              </div>
              <div className="login-tagline">Intelligence Redefined</div>
            </div>
          </div>

          <div className="login-brand-divider" />

          <h1 className="login-hero-heading">
            Decisions, backed by <span>evidence.</span>
          </h1>

          <p className="login-hero-description">
            Transform complex business data into meaningful insights.
            Understand performance, discover opportunities and make
            smarter decisions with VentureX.
          </p>

          <div className="login-features">
            <div className="login-feature">
              <div className="login-feature-icon">◈</div>
              <span>Understand</span>
            </div>
            <div className="login-feature">
              <div className="login-feature-icon">⌁</div>
              <span>Discover</span>
            </div>
            <div className="login-feature">
              <div className="login-feature-icon">↗</div>
              <span>Decide</span>
            </div>
          </div>
        </section>

        {/* Sign-in section */}
        <section className="login-wrapper">
          <div className="login-card">
            <div className="login-label">WELCOME BACK</div>

            <h2 className="login-title">Sign in to VentureX</h2>

            <p className="login-subtitle">
              Access your intelligence dashboard and continue
              making informed business decisions.
            </p>

            <form className="login-form" onSubmit={submit} noValidate>
              <div className="login-form-group">
                <label htmlFor="login-username">Username</label>
                <div className="login-input-wrap">
                  <input
                    id="login-username"
                    name="username"
                    type="text"
                    autoComplete="username"
                    placeholder="Enter your username"
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                  />
                </div>
              </div>

              <div className="login-form-group">
                <label htmlFor="login-password">Password</label>
                <div className="login-input-wrap">
                  <input
                    id="login-password"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    className="login-password-input"
                    placeholder="Enter your password"
                    value={password}
                    onChange={(event) => setPassword(event.target.value)}
                  />
                  <button
                    className="login-toggle-password"
                    type="button"
                    onClick={() => setShowPassword((value) => !value)}
                    aria-label={showPassword ? "Hide password" : "Show password"}
                  >
                    {showPassword ? "Hide" : "Show"}
                  </button>
                </div>
              </div>

              {error && (
                <p role="alert" className="login-error">
                  {error}
                </p>
              )}

              <button
                type="submit"
                className="login-button"
                disabled={submitting}
              >
                {submitting ? (
                  <>
                    <Loader2 size={15} className="animate-spin" aria-hidden="true" />
                    Signing in…
                  </>
                ) : (
                  <>
                    Sign in <span aria-hidden="true">→</span>
                  </>
                )}
              </button>
            </form>

            <div className="login-footer">
              Powered by <span>VENTUREX</span>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
