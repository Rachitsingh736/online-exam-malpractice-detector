import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api";

export default function ForgotPasswordPage() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  return (
    <div className="min-h-[100dvh] flex items-center justify-center p-6">
      <form
        className="card w-full max-w-md p-8 space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setBusy(true);
          setError(null);
          try {
            const res = await api<{ message: string }>("/api/auth/forgot", {
              method: "POST",
              body: JSON.stringify({ email }),
            });
            setMessage(res.message);
          } catch (err) {
            setError(err instanceof Error ? err.message : "Request failed");
          } finally {
            setBusy(false);
          }
        }}
      >
        <h2 className="text-2xl font-semibold">Reset password</h2>
        <p className="text-sm text-slate-500">If the account is active, a reset link is sent. This page does not say whether the email exists.</p>
        <label className="block text-sm font-medium">
          Email address
          <input className="field" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </label>
        {message && <p className="text-sm text-slate-700">{message}</p>}
        {error && <p className="text-sm text-red-700">{error}</p>}
        <button className="btn-primary w-full" disabled={busy}>
          {busy ? "Requesting…" : "Request reset"}
        </button>
        <Link className="text-sm text-indigo-700" to="/login">
          Back to sign in
        </Link>
      </form>
    </div>
  );
}
