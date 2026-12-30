import React, { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../stores/authStore";
import { ShieldCheck } from "lucide-react";

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await login(email, password);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign in failed");
    } finally {
      setBusy(false);
    }
  };

  const quickFill = (role: "admin" | "editor" | "viewer") => {
    if (role === "admin") {
      setEmail("admin@acme-enterprise.io");
      setPassword("AdminPassword!2026");
    } else if (role === "editor") {
      setEmail("editor@acme-enterprise.io");
      setPassword("EditorPassword!2026");
    } else {
      setEmail("viewer@acme-enterprise.io");
      setPassword("ViewerPassword!2026");
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex items-center justify-center p-4">
      <div className="w-full max-w-md panel-card p-7">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-9 h-9 rounded bg-cobalt flex items-center justify-center font-mono text-sm font-bold text-white">
            EK
          </div>
          <div>
            <h1 className="text-lg font-semibold text-ink leading-tight">
              Enterprise Knowledge Intelligence
            </h1>
            <p className="text-xs text-muted">Evidence-backed hybrid RAG workbench</p>
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="p-2.5 rounded border border-crimson/40 bg-crimson/10 text-xs text-crimson">
              {error}
            </div>
          )}
          <div>
            <label className="block text-xs text-muted mb-1">Work email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="input-field"
              placeholder="name@company.com"
            />
          </div>
          <div>
            <label className="block text-xs text-muted mb-1">Password</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="input-field"
              placeholder="Enter password"
            />
          </div>
          <button type="submit" disabled={busy} className="btn-primary w-full">
            {busy ? "Signing in..." : "Sign in"}
          </button>
        </form>

        <div className="mt-5 pt-4 border-t border-rule">
          <div className="text-[11px] text-muted mb-2 flex items-center gap-1.5">
            <ShieldCheck className="w-3.5 h-3.5 text-amber" />
            <span>Seeded demo accounts</span>
          </div>
          <div className="grid grid-cols-3 gap-2">
            <button type="button" onClick={() => quickFill("admin")} className="btn-secondary text-xs py-1">
              Admin
            </button>
            <button type="button" onClick={() => quickFill("editor")} className="btn-secondary text-xs py-1">
              Editor
            </button>
            <button type="button" onClick={() => quickFill("viewer")} className="btn-secondary text-xs py-1">
              Viewer
            </button>
          </div>
        </div>

        <p className="mt-5 text-center text-xs text-muted">
          New organization?{" "}
          <Link to="/register" className="text-blue-400 hover:underline">
            Create an account
          </Link>
        </p>
      </div>
    </div>
  );
}

export function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await register(email, password, fullName, orgName);
      navigate("/dashboard");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Registration failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-canvas flex items-center justify-center p-4">
      <div className="w-full max-w-md panel-card p-7">
        <h1 className="text-lg font-semibold text-ink mb-1">Create enterprise workspace</h1>
        <p className="text-xs text-muted mb-5">Provisions an isolated tenant organization with RBAC.</p>
        <form onSubmit={handleSubmit} className="space-y-3.5">
          {error && (
            <div className="p-2.5 rounded border border-crimson/40 bg-crimson/10 text-xs text-crimson">
              {error}
            </div>
          )}
          <div>
            <label className="block text-xs text-muted mb-1">Full name</label>
            <input required value={fullName} onChange={(e) => setFullName(e.target.value)} className="input-field" />
          </div>
          <div>
            <label className="block text-xs text-muted mb-1">Organization name</label>
            <input required value={orgName} onChange={(e) => setOrgName(e.target.value)} className="input-field" />
          </div>
          <div>
            <label className="block text-xs text-muted mb-1">Work email</label>
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="input-field" />
          </div>
          <div>
            <label className="block text-xs text-muted mb-1">Password (min 8 chars)</label>
            <input type="password" minLength={8} required value={password} onChange={(e) => setPassword(e.target.value)} className="input-field" />
          </div>
          <button type="submit" disabled={busy} className="btn-primary w-full">
            {busy ? "Creating workspace..." : "Create workspace"}
          </button>
        </form>
        <p className="mt-4 text-center text-xs text-muted">
          Already registered?{" "}
          <Link to="/login" className="text-blue-400 hover:underline">
            Sign in
          </Link>
        </p>
      </div>
    </div>
  );
}
