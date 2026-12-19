import { useQueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useState } from "react";
import { clearExamStorage } from "./attemptQueue";
import { api, ensureCsrf, type User } from "./api";

type AuthState = {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
};

const Ctx = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);
  const qc = useQueryClient();

  const refresh = async () => {
    try {
      await ensureCsrf();
      const me = await api<User>("/api/auth/me");
      setUser(me);
    } catch {
      qc.clear();
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void refresh();
  }, []);

  const value = useMemo<AuthState>(
    () => ({
      user,
      loading,
      refresh,
      login: async (email, password) => {
        await ensureCsrf();
        const me = await api<User>("/api/auth/login", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        qc.clear();
        setUser(me);
        return me;
      },
      logout: async () => {
        try {
          await api("/api/auth/logout", { method: "POST" });
        } finally {
          clearExamStorage();
          qc.clear();
          setUser(null);
        }
      },
    }),
    [user, loading, qc],
  );

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useAuth() {
  const ctx = useContext(Ctx);
  if (!ctx) throw new Error("useAuth outside provider");
  return ctx;
}
