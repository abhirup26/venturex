import { useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Loader2 } from "lucide-react";

import { errorMessage, postJson } from "@/services/api";
import { useAuth } from "@/context/auth-context";
import { AuthBrandPanel } from "@/components/auth/AuthBrandPanel";

type PublicRole = "viewer" | "analyst";

interface RegisterResponse {
  id: number;
  username: string;
  role: string;
}

const EMAIL_PATTERN = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const USERNAME_PATTERN = /^[A-Za-z0-9_.-]+$/;

export default function SignupPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<PublicRole>("analyst");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  if (user) {
    return <Navigate to="/" replace />;
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const name = username.trim();
    const mail = email.trim();
    if (!name || !mail || !password) {
      setError("Enter a username, an email address and a password.");
      return;
    }
    if (name.length < 3 || !USERNAME_PATTERN.test(name)) {
      setError("Use 3 to 50 letters, numbers, dots, dashes or underscores for the username.");
      return;
    }
    if (!EMAIL_PATTERN.test(mail)) {
      setError("Enter a valid email address.");
      return;
    }
    if (password.length < 8) {
      setError("Use at least 8 characters for the password.");
      return;
    }
    if (role !== "viewer" && role !== "analyst") {
      setError("Choose the viewer or analyst role.");
      return;
    }
    setError("");
    setSubmitting(true);
    try {
      // Public sign-up only creates viewer or analyst accounts. The backend
      // rejects any other role even if this check is bypassed.
      await postJson<RegisterResponse>("/auth/register", {
        username: name,
        email: mail,
        password,
        role,
      });
      navigate("/login", {
        replace: true,
        state: { notice: "Account created. Sign in with your new account." },
      });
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

        <section className="login-wrapper">
          <div className="login-card">
            <div className="login-label">GET STARTED</div>

            <h2 className="login-title">Create your VentureX account</h2>

            <p className="login-subtitle">
              Pick a role, set your details and open your intelligence
              dashboard.
            </p>

            <form className="login-form" onSubmit={submit} noValidate>
              <div className="login-form-group">
                <label htmlFor="signup-username">Username</label>
                <div className="login-input-wrap">
                  <input
                    id="signup-username"
                    name="username"
                    type="text"
                    autoComplete="username"
                    placeholder="Enter a username"
                    value={username}
                    onChange={(event) => setUsername(event.target.value)}
                  />
                </div>
              </div>

              <div className="login-form-group">
                <label htmlFor="signup-email">Email address</label>
                <div className="login-input-wrap">
                  <input
                    id="signup-email"
                    name="email"
                    type="email"
                    autoComplete="email"
                    placeholder="Enter your email address"
                    value={email}
                    onChange={(event) => setEmail(event.target.value)}
                  />
                </div>
              </div>

              <div className="login-form-group">
                <label htmlFor="signup-password">Password</label>
                <div className="login-input-wrap">
                  <input
                    id="signup-password"
                    name="password"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    className="login-password-input"
                    placeholder="At least 8 characters"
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

              <div className="login-form-group">
                <label htmlFor="signup-role">Role</label>
                <div className="login-input-wrap">
                  <select
                    id="signup-role"
                    name="role"
                    className="login-select"
                    value={role}
                    onChange={(event) => setRole(event.target.value as PublicRole)}
                  >
                    <option value="analyst">Analyst</option>
                    <option value="viewer">Viewer</option>
                  </select>
                </div>
                <p className="login-role-hint">
                  {role === "viewer"
                    ? "Viewer: view dashboards and reports."
                    : "Analyst: view dashboards and create reports."}
                </p>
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
                    Creating account…
                  </>
                ) : (
                  <>
                    Create account <span aria-hidden="true">→</span>
                  </>
                )}
              </button>
            </form>

            <p className="login-switch">
              Already have an account? <Link to="/login">Sign in</Link>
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
