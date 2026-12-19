import { useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api";

function SecretField({ label, value, onChange }: { label: string; value: string; onChange: (value: string) => void }) {
  const [visible, setVisible] = useState(false);
  return (
    <label className="block text-sm font-medium">
      {label}
      <span className="relative mt-1 block">
        <input
          className="field pr-20"
          type={visible ? "text" : "password"}
          minLength={8}
          required
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete="new-password"
        />
        <button
          type="button"
          className="absolute right-3 top-3 text-xs font-medium text-indigo-700"
          aria-label={visible ? `Hide ${label}` : `Show ${label}`}
          aria-pressed={visible}
          onClick={() => setVisible((current) => !current)}
        >
          {visible ? "Hide" : "Show"}
        </button>
      </span>
    </label>
  );
}

export default function ActivatePage({ purpose }: { purpose: "activate" | "reset" }) {
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const title = purpose === "activate" ? "Activate account" : "Choose a new password";

  return (
    <div className="min-h-[100dvh] flex items-center justify-center p-6">
      <form
        className="card w-full max-w-md p-8 space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          if (password !== confirm) {
            setError("Passwords do not match");
            return;
          }
          if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) {
            setError("Use at least 8 characters with a letter and a number");
            return;
          }
          setBusy(true);
          setError(null);
          try {
            await api(`/api/auth/${purpose}`, { method: "POST", body: JSON.stringify({ token, new_password: password }) });
            setDone(true);
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not save password");
          } finally {
            setBusy(false);
          }
        }}
      >
        <h2 className="text-2xl font-semibold">{title}</h2>
        <p className="text-sm text-slate-500">Choose a password of at least 8 characters, including a letter and a number. The link works once.</p>
        {!token && <p className="text-sm text-red-700">This page needs a token from your activation or reset link.</p>}
        <SecretField label="New password" value={password} onChange={setPassword} />
        <SecretField label="Confirm password" value={confirm} onChange={setConfirm} />
        {done && <p className="text-sm text-emerald-700">Password saved. You can sign in.</p>}
        {error && <p className="text-sm text-red-700">{error}</p>}
        <button className="btn-primary w-full" disabled={busy || !token || done}>
          {busy ? "Saving…" : "Save password"}
        </button>
        <Link className="text-sm text-indigo-700" to="/login">
          Sign in
        </Link>
      </form>
    </div>
  );
}
