import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../../lib/auth";
import { homePath } from "../../lib/api";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    setError(null);
    try {
      const user = await login(email.trim(), password);
      navigate(homePath(user));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-[100dvh] grid lg:grid-cols-2">
      <section className="hidden lg:flex flex-col justify-between p-12 text-white" style={{ background: "#0b1220" }}>
        <div>
          <p className="text-xs uppercase tracking-[0.22em] text-indigo-300">Examination platform</p>
          <div className="mt-10 h-10 w-10 rounded-xl bg-indigo-500" aria-hidden="true" />
          <h1 className="mt-6 text-4xl font-semibold leading-tight max-w-md">Online Exam Malpractice Detector</h1>
          <p className="mt-4 max-w-md text-slate-300 leading-relaxed">
            A university workspace for scheduled examinations, academic results, and experimental behavioral review. Model scores are not proof of misconduct.
          </p>
        </div>
        <p className="text-sm text-slate-400">Authorized accounts only. Contact your institution administrator for access.</p>
      </section>
      <section className="flex items-center justify-center p-6 sm:p-10">
        <form onSubmit={onSubmit} className="card w-full max-w-md p-6 sm:p-8 space-y-4">
          <div>
            <h2 className="text-2xl font-semibold">Sign in</h2>
            <p className="text-sm text-slate-500 mt-1">Use the email and password for your activated account.</p>
          </div>
          <label className="block text-sm font-medium">
            Email address
            <input className="field" value={email} onChange={(e) => setEmail(e.target.value)} type="email" autoComplete="username" required />
          </label>
          <label className="block text-sm font-medium">
            Password
            <span className="relative block">
              <input
                className="field pr-16"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                type={show ? "text" : "password"}
                autoComplete="current-password"
                required
                minLength={8}
              />
              <button type="button" className="absolute right-3 top-3 text-xs text-indigo-700" onClick={() => setShow((v) => !v)}>
                {show ? "Hide" : "Show"}
              </button>
            </span>
          </label>
          {error && (
            <p className="text-sm text-red-700" role="alert">
              {error}
            </p>
          )}
          <button disabled={busy} className="btn-primary w-full">
            {busy ? "Signing in…" : "Sign in"}
          </button>
          <div className="flex justify-between text-sm">
            <Link className="text-indigo-700" to="/forgot">
              Forgot password
            </Link>
            <span className="text-slate-500">Need an account? Ask an administrator.</span>
          </div>
        </form>
      </section>
    </div>
  );
}
