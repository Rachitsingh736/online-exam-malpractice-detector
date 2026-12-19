import { useState } from "react";
import { useAuth } from "../lib/auth";
import { api } from "../lib/api";

export default function PasswordGate({ children }: { children: React.ReactNode }) {
  const { user, refresh } = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [error, setError] = useState<string | null>(null);
  if (!user?.must_change_password) return <>{children}</>;
  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <form
        className="card p-8 max-w-md w-full space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          try {
            await api("/api/auth/password", {
              method: "POST",
              body: JSON.stringify({ current_password: current, new_password: next }),
            });
            await refresh();
          } catch (err) {
            setError(err instanceof Error ? err.message : "Could not update password");
          }
        }}
      >
        <h2 className="text-xl font-semibold">Set a new password</h2>
        <p className="text-sm text-slate-500">Your teacher created this account with a temporary password. Choose a new one before continuing.</p>
        <input className="field" type="password" minLength={8} required placeholder="Temporary password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        <input className="field" type="password" minLength={8} required placeholder="New password" value={next} onChange={(e) => setNext(e.target.value)} />
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button className="btn-primary w-full">Update password</button>
      </form>
    </div>
  );
}
