import { useCallback, useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";

import { errorMessage, postJson } from "@/services/api";
import { useAuth } from "@/context/auth-context";
import { LoginIntro } from "@/components/auth/LoginIntro";
import { AuthBrandPanel } from "@/components/auth/AuthBrandPanel";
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
  const notice = (location.state as { notice?: string } | null)?.notice || "";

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
        <AuthBrandPanel />

        {/* Sign-in section */}
        <section className="login-wrapper">
          <div className="login-card">
            <div className="login-label">WELCOME BACK</div>

            <h2 className="login-title">Sign in to VentureX</h2>

            <p className="login-subtitle">
              Access your intelligence dashboard and continue
              making informed business decisions.
            </p>

            <p className="login-rule">
              You must have an existing account before you can sign in.
            </p>

            <form className="login-form" onSubmit={submit} noValidate>
              {notice && (
                <p role="status" className="login-notice">
                  {notice}
                </p>
              )}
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

            <p className="login-switch">
              New to VentureX? <Link to="/signup">Create an account</Link>
            </p>

            <div className="login-footer">
              Powered by <span>VENTUREX</span>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
}
