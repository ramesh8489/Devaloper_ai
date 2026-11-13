import React, { useState } from "react";
import { Cpu, Lock, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../services/apiClient";

export const AuthPage: React.FC = () => {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(username, password);
      } else {
        await register({ username, email, password, display_name: displayName });
      }
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Unable to reach DevForge AI backend.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="min-vh-100 d-flex align-items-center justify-content-center p-3">
      <div className="row g-4 align-items-center" style={{ maxWidth: 960, width: "100%" }}>
        <div className="col-lg-6">
          <span className="badge df-badge-phase mb-3">DevForge AI • Phase 1 Foundation</span>
          <h1 className="display-6 fw-bold text-white mb-3">
            Describe Your Idea.
            <br />
            AI Builds Your Software.
          </h1>
          <p className="text-secondary mb-4">
            Enterprise-grade multi-agent workspace built for hybrid local (Ollama) and cloud LLM
            orchestration with strict project ownership isolation and sandboxed execution boundaries.
          </p>
          <div className="d-flex flex-column gap-2 text-secondary small">
            <div className="d-flex align-items-center gap-2">
              <ShieldCheck size={16} className="text-info" />
              <span>Private project isolation & encrypted provider credentials</span>
            </div>
            <div className="d-flex align-items-center gap-2">
              <Cpu size={16} className="text-primary" />
              <span>Local Ollama first + explicit consent for cloud code transmission</span>
            </div>
            <div className="d-flex align-items-center gap-2">
              <Lock size={16} className="text-success" />
              <span>JWT authentication with refresh token rotation & audit logging</span>
            </div>
          </div>
        </div>

        <div className="col-lg-6">
          <div className="df-card p-4">
            <div className="btn-group w-100 mb-4" role="tablist">
              <button
                type="button"
                className={`btn btn-sm ${mode === "login" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => {
                  setMode("login");
                  setError(null);
                }}
              >
                Sign In
              </button>
              <button
                type="button"
                className={`btn btn-sm ${mode === "register" ? "btn-primary" : "btn-outline-secondary"}`}
                onClick={() => {
                  setMode("register");
                  setError(null);
                }}
              >
                Create Account
              </button>
            </div>

            {error && (
              <div className="alert alert-danger py-2 small" role="alert">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="d-flex flex-column gap-3">
              <div>
                <label className="form-label small text-secondary" htmlFor="auth-username">
                  {mode === "login" ? "Username or Email" : "Username"}
                </label>
                <input
                  id="auth-username"
                  type="text"
                  className="form-control bg-dark border-secondary-subtle text-light"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                />
              </div>

              {mode === "register" && (
                <>
                  <div>
                    <label className="form-label small text-secondary" htmlFor="auth-email">
                      Email Address
                    </label>
                    <input
                      id="auth-email"
                      type="email"
                      className="form-control bg-dark border-secondary-subtle text-light"
                      value={email}
                      onChange={(e) => setEmail(e.target.value)}
                      required
                    />
                  </div>
                  <div>
                    <label className="form-label small text-secondary" htmlFor="auth-display">
                      Display Name
                    </label>
                    <input
                      id="auth-display"
                      type="text"
                      className="form-control bg-dark border-secondary-subtle text-light"
                      value={displayName}
                      onChange={(e) => setDisplayName(e.target.value)}
                    />
                  </div>
                </>
              )}

              <div>
                <label className="form-label small text-secondary" htmlFor="auth-password">
                  Password
                </label>
                <input
                  id="auth-password"
                  type="password"
                  className="form-control bg-dark border-secondary-subtle text-light"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={8}
                  required
                />
              </div>

              <button type="submit" className="btn btn-primary w-100 mt-2" disabled={submitting}>
                {submitting
                  ? "Authenticating..."
                  : mode === "login"
                  ? "Sign In to DevForge AI"
                  : "Register Developer Account"}
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
};

