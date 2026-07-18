import React, { useState, useCallback } from "react";
import { useAuthStore } from "../store/auth";

const API_BASE = import.meta.env.VITE_API_URL ?? "";

type Mode = "login" | "register";

// ── Password strength calculator ──────────────────────────────────────────────

interface StrengthResult {
  score: 0 | 1 | 2 | 3 | 4;
  label: string;
  color: string;
  tips: string[];
}

function getPasswordStrength(pw: string): StrengthResult {
  const tips: string[] = [];
  let score = 0;
  if (pw.length >= 12) score++;
  else tips.push("At least 12 characters");
  if (/[A-Z]/.test(pw)) score++;
  else tips.push("One uppercase letter");
  if (/[0-9]/.test(pw)) score++;
  else tips.push("One digit");
  if (/[!@#$%^&*()_+\-=\[\]{};':"\\|,.<>\/?`~]/.test(pw)) score++;
  else tips.push("One special character");

  const labels = ["Very Weak", "Weak", "Fair", "Strong", "Very Strong"];
  const colors = ["#ef4444", "#f97316", "#eab308", "#22c55e", "#10b981"];
  return {
    score: score as 0 | 1 | 2 | 3 | 4,
    label: labels[score],
    color: colors[score],
    tips,
  };
}

// ── Secure fetch helper — adds CSRF + Request-ID headers ──────────────────────

let _reqCounter = 0;
function secureHeaders(extra?: Record<string, string>): Record<string, string> {
  return {
    "X-Requested-With": "XMLHttpRequest",
    "X-Request-ID": `fe-${Date.now()}-${++_reqCounter}`,
    ...extra,
  };
}

// ── Component ─────────────────────────────────────────────────────────────────

export const LoginPage: React.FC = () => {
  const [mode, setMode] = useState<Mode>("login");
  const [username, setUsername] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [successMsg, setSuccessMsg] = useState("");
  const [loading, setLoading] = useState(false);
  const [lockedUntil, setLockedUntil] = useState<number | null>(null);
  const { setTokens, setUser } = useAuthStore();

  const strength = mode === "register" && password ? getPasswordStrength(password) : null;
  const isLocked = lockedUntil !== null && Date.now() < lockedUntil;

  const handleSubmit = useCallback(
    async (e: React.FormEvent) => {
      e.preventDefault();
      if (isLocked) return;
      setError("");
      setSuccessMsg("");
      setLoading(true);

      try {
        if (mode === "register") {
          // ── Client-side password validation before hitting the server ──────
          const s = getPasswordStrength(password);
          if (s.score < 4) {
            setError("Password too weak. Missing: " + s.tips.join(", ") + ".");
            setLoading(false);
            return;
          }

          const res = await fetch(`${API_BASE}/api/v1/auth/register`, {
            method: "POST",
            headers: secureHeaders({ "Content-Type": "application/json" }),
            body: JSON.stringify({ username, email, password }),
          });
          if (!res.ok) {
            const d = await res.json();
            const det = d.detail;
            const msg = Array.isArray(det)
              ? det.map((e: { msg: string }) => e.msg).join("; ")
              : det ?? "Registration failed";
            throw new Error(_sanitizeErrorMsg(msg));
          }
          setSuccessMsg("Account created! Please sign in.");
          setMode("login");
          setPassword("");
          setEmail("");
          return;
        }

        // ── Login ─────────────────────────────────────────────────────────────
        const form = new URLSearchParams();
        form.set("username", username);
        form.set("password", password);

        const res = await fetch(`${API_BASE}/api/v1/auth/token`, {
          method: "POST",
          headers: secureHeaders({
            "Content-Type": "application/x-www-form-urlencoded",
          }),
          body: form,
        });

        if (!res.ok) {
          if (res.status === 429) {
            // Rate limited / locked — parse retry-after or use default
            const d = await res.json().catch(() => ({}));
            const detail: string = d.detail ?? "Too many attempts. Please wait before trying again.";
            setLockedUntil(Date.now() + 15 * 60 * 1000); // 15 min UI lockout
            throw new Error(_sanitizeErrorMsg(detail));
          }
          const d = await res.json();
          const det = d.detail;
          throw new Error(_sanitizeErrorMsg(
            Array.isArray(det) ? det.map((e: { msg: string }) => e.msg).join("; ") : det ?? "Login failed"
          ));
        }

        const data = await res.json();
        setTokens(data.access_token, data.refresh_token);

        // Fetch /me to get username + role
        const meRes = await fetch(`${API_BASE}/api/v1/auth/me`, {
          headers: secureHeaders({ Authorization: `Bearer ${data.access_token}` }),
        });
        if (meRes.ok) {
          const me = await meRes.json();
          setUser(me.username, me.role);
        }
      } catch (err: unknown) {
        setError(err instanceof Error ? err.message : "An unexpected error occurred");
      } finally {
        setLoading(false);
      }
    },
    [mode, username, email, password, isLocked, setTokens, setUser]
  );

  const switchMode = () => {
    setMode(mode === "login" ? "register" : "login");
    setError("");
    setSuccessMsg("");
    setPassword("");
    setLockedUntil(null);
  };

  return (
    <div style={styles.page}>
      {/* Animated background orbs */}
      <div style={styles.orb1} />
      <div style={styles.orb2} />

      <div style={styles.card}>
        {/* Header */}
        <div style={styles.header}>
          <div style={styles.logoIcon}>⚡</div>
          <h1 style={styles.title}>Trading Intelligence</h1>
          <p style={styles.subtitle}>
            {mode === "login" ? "Sign in to your account" : "Create a new account"}
          </p>
        </div>

        {/* Mode tabs */}
        <div style={styles.tabs}>
          <button
            style={{ ...styles.tab, ...(mode === "login" ? styles.tabActive : {}) }}
            onClick={() => setMode("login")}
            type="button"
          >
            Sign In
          </button>
          <button
            style={{ ...styles.tab, ...(mode === "register" ? styles.tabActive : {}) }}
            onClick={() => setMode("register")}
            type="button"
          >
            Register
          </button>
        </div>

        <form onSubmit={handleSubmit} style={styles.form}>
          <Field
            label="Username"
            type="text"
            value={username}
            onChange={setUsername}
            autoComplete="username"
            placeholder="your_username"
          />

          {mode === "register" && (
            <Field
              label="Email"
              type="email"
              value={email}
              onChange={setEmail}
              autoComplete="email"
              placeholder="you@example.com"
            />
          )}

          {/* Password field with show/hide toggle */}
          <div style={{ position: "relative" }}>
            <Field
              label="Password"
              type={showPassword ? "text" : "password"}
              value={password}
              onChange={setPassword}
              autoComplete={mode === "login" ? "current-password" : "new-password"}
              placeholder={mode === "register" ? "Min 12 chars, uppercase, digit, symbol" : ""}
            />
            <button
              type="button"
              onClick={() => setShowPassword((v) => !v)}
              style={styles.eyeBtn}
              aria-label={showPassword ? "Hide password" : "Show password"}
            >
              {showPassword ? "🙈" : "👁"}
            </button>
          </div>

          {/* Password strength meter (register only) */}
          {strength && password && (
            <div style={styles.strengthWrap}>
              <div style={styles.strengthBarTrack}>
                {[0, 1, 2, 3].map((i) => (
                  <div
                    key={i}
                    style={{
                      ...styles.strengthBarSegment,
                      background: i < strength.score ? strength.color : "#2d3148",
                      transition: "background 0.3s ease",
                    }}
                  />
                ))}
              </div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <span style={{ fontSize: 11, color: strength.color, fontWeight: 700 }}>
                  {strength.label}
                </span>
                {strength.tips.length > 0 && (
                  <span style={{ fontSize: 11, color: "#64748b" }}>
                    Need: {strength.tips.join(", ")}
                  </span>
                )}
              </div>
            </div>
          )}

          {/* Lockout warning */}
          {isLocked && (
            <div style={styles.lockoutBanner}>
              🔒 Too many failed attempts. Please wait ~15 minutes before trying again.
            </div>
          )}

          {/* Error message */}
          {error && (
            <div style={styles.errorBox} role="alert">
              ⚠️ {error}
            </div>
          )}

          {/* Success message */}
          {successMsg && (
            <div style={styles.successBox} role="status">
              ✅ {successMsg}
            </div>
          )}

          <button
            id="auth-submit-btn"
            type="submit"
            disabled={loading || isLocked || (mode === "register" && (strength?.score ?? 0) < 4)}
            style={{
              ...styles.submitBtn,
              opacity: (loading || isLocked || (mode === "register" && (strength?.score ?? 0) < 4)) ? 0.45 : 1,
              cursor: (loading || isLocked || (mode === "register" && (strength?.score ?? 0) < 4)) ? "not-allowed" : "pointer",
              transform: "none",
            }}
          >
            {loading ? (
              <span style={styles.spinner}>⟳ Please wait…</span>
            ) : mode === "login" ? (
              "Sign In →"
            ) : (
              "Create Account →"
            )}
          </button>
        </form>

        <p style={styles.switchText}>
          {mode === "login" ? "Don't have an account? " : "Already have one? "}
          <button onClick={switchMode} style={styles.switchBtn} type="button">
            {mode === "login" ? "Register" : "Sign In"}
          </button>
        </p>

        {/* Security badge */}
        <div style={styles.securityBadge}>
          🔐 256-bit encrypted · JWT secured · Rate protected
        </div>
      </div>
    </div>
  );
};

// ── Error sanitizer — strip server internals from displayed messages ──────────

function _sanitizeErrorMsg(msg: string): string {
  // Remove any stack trace or path-like content that shouldn't be shown
  return msg
    .replace(/File ".*?"/g, "")
    .replace(/line \d+/gi, "")
    .replace(/Traceback.*$/s, "")
    .trim()
    .slice(0, 200); // max display length
}

// ── Field component ───────────────────────────────────────────────────────────

const Field: React.FC<{
  label: string;
  type: string;
  value: string;
  onChange: (v: string) => void;
  autoComplete?: string;
  placeholder?: string;
}> = ({ label, type, value, onChange, autoComplete, placeholder }) => (
  <label style={styles.fieldWrap}>
    <span style={styles.fieldLabel}>{label}</span>
    <input
      type={type}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      autoComplete={autoComplete}
      placeholder={placeholder}
      required
      style={styles.input}
    />
  </label>
);

// ── Styles ────────────────────────────────────────────────────────────────────

const styles: Record<string, React.CSSProperties> = {
  page: {
    minHeight: "100vh",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: "radial-gradient(ellipse at 20% 50%, #0d1b3e 0%, #080c1a 60%, #000 100%)",
    position: "relative",
    overflow: "hidden",
    fontFamily: "'Inter', 'Segoe UI', sans-serif",
  },
  orb1: {
    position: "absolute",
    width: 400,
    height: 400,
    borderRadius: "50%",
    background: "radial-gradient(circle, rgba(99,102,241,0.15) 0%, transparent 70%)",
    top: -100,
    left: -100,
    pointerEvents: "none",
  },
  orb2: {
    position: "absolute",
    width: 300,
    height: 300,
    borderRadius: "50%",
    background: "radial-gradient(circle, rgba(16,185,129,0.1) 0%, transparent 70%)",
    bottom: -50,
    right: -50,
    pointerEvents: "none",
  },
  card: {
    background: "rgba(15, 20, 40, 0.85)",
    backdropFilter: "blur(24px)",
    WebkitBackdropFilter: "blur(24px)",
    border: "1px solid rgba(99,102,241,0.2)",
    borderRadius: 20,
    padding: "36px 40px",
    width: 400,
    boxShadow: "0 25px 60px rgba(0,0,0,0.6), 0 0 0 1px rgba(255,255,255,0.05)",
    position: "relative",
    zIndex: 1,
  },
  header: {
    textAlign: "center",
    marginBottom: 24,
  },
  logoIcon: {
    fontSize: 36,
    marginBottom: 8,
    display: "block",
  },
  title: {
    fontSize: 22,
    fontWeight: 800,
    margin: 0,
    background: "linear-gradient(135deg, #818cf8, #34d399)",
    WebkitBackgroundClip: "text",
    WebkitTextFillColor: "transparent",
    backgroundClip: "text",
  },
  subtitle: {
    color: "#64748b",
    fontSize: 13,
    margin: "6px 0 0",
  },
  tabs: {
    display: "flex",
    background: "#0f1117",
    borderRadius: 10,
    padding: 3,
    marginBottom: 24,
    gap: 2,
  },
  tab: {
    flex: 1,
    padding: "8px 0",
    border: "none",
    borderRadius: 8,
    background: "transparent",
    color: "#64748b",
    fontSize: 13,
    fontWeight: 600,
    cursor: "pointer",
    transition: "all 0.2s",
  },
  tabActive: {
    background: "rgba(99,102,241,0.2)",
    color: "#818cf8",
    boxShadow: "0 0 0 1px rgba(99,102,241,0.3)",
  },
  form: {
    display: "flex",
    flexDirection: "column",
    gap: 14,
  },
  fieldWrap: {
    display: "flex",
    flexDirection: "column",
    gap: 5,
  },
  fieldLabel: {
    fontSize: 12,
    color: "#94a3b8",
    fontWeight: 600,
    textTransform: "uppercase",
    letterSpacing: "0.05em",
  },
  input: {
    background: "rgba(255,255,255,0.04)",
    border: "1px solid rgba(255,255,255,0.1)",
    borderRadius: 10,
    padding: "11px 14px",
    color: "#e2e8f0",
    fontSize: 14,
    outline: "none",
    transition: "border-color 0.2s, box-shadow 0.2s",
    width: "100%",
    boxSizing: "border-box",
  },
  eyeBtn: {
    position: "absolute",
    right: 12,
    bottom: 10,
    background: "none",
    border: "none",
    cursor: "pointer",
    fontSize: 16,
    color: "#64748b",
    padding: 0,
  },
  strengthWrap: {
    display: "flex",
    flexDirection: "column",
    gap: 6,
  },
  strengthBarTrack: {
    display: "flex",
    gap: 4,
    height: 4,
  },
  strengthBarSegment: {
    flex: 1,
    borderRadius: 4,
  },
  lockoutBanner: {
    background: "rgba(239,68,68,0.1)",
    border: "1px solid rgba(239,68,68,0.3)",
    borderRadius: 10,
    padding: "10px 14px",
    color: "#fca5a5",
    fontSize: 12,
    fontWeight: 600,
    textAlign: "center",
  },
  errorBox: {
    background: "rgba(239,68,68,0.08)",
    border: "1px solid rgba(239,68,68,0.25)",
    borderRadius: 10,
    padding: "10px 14px",
    color: "#f87171",
    fontSize: 13,
  },
  successBox: {
    background: "rgba(34,197,94,0.08)",
    border: "1px solid rgba(34,197,94,0.25)",
    borderRadius: 10,
    padding: "10px 14px",
    color: "#4ade80",
    fontSize: 13,
  },
  submitBtn: {
    background: "linear-gradient(135deg, #4f46e5, #7c3aed)",
    border: "none",
    borderRadius: 12,
    padding: "13px",
    color: "#fff",
    fontWeight: 700,
    fontSize: 15,
    letterSpacing: "0.02em",
    transition: "transform 0.15s, box-shadow 0.15s",
    boxShadow: "0 4px 20px rgba(99,102,241,0.35)",
    marginTop: 4,
  },
  spinner: {
    display: "inline-block",
    animation: "spin 1s linear infinite",
  },
  switchText: {
    marginTop: 20,
    fontSize: 13,
    color: "#64748b",
    textAlign: "center",
  },
  switchBtn: {
    background: "none",
    border: "none",
    color: "#818cf8",
    cursor: "pointer",
    fontWeight: 600,
    fontSize: 13,
  },
  securityBadge: {
    marginTop: 20,
    textAlign: "center",
    fontSize: 11,
    color: "#334155",
    letterSpacing: "0.03em",
  },
};
