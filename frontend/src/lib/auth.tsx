import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, setUnauthorizedHandler, tokenStore } from "./api";
import { googleSignOut } from "./google";
import type { Role, User } from "./types";

interface AuthState {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, fullName: string, password: string) => Promise<void>;
  loginWithGoogle: (credential: string) => Promise<User>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
  can: (min: Role) => boolean;
}

const RANK: Record<Role, number> = { viewer: 0, analyst: 1, admin: 2 };
const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  const clear = useCallback(() => {
    tokenStore.clear();
    setUser(null);
  }, []);

  const refresh = useCallback(async () => {
    if (!tokenStore.get()) {
      setLoading(false);
      return;
    }
    try {
      setUser(await api.get<User>("/auth/me"));
    } catch {
      clear();
    } finally {
      setLoading(false);
    }
  }, [clear]);

  useEffect(() => {
    setUnauthorizedHandler(clear);
    void refresh();
  }, [refresh, clear]);

  const login = useCallback(async (email: string, password: string) => {
    const r = await api.post<{ access_token: string; user: User }>("/auth/login", { email, password });
    tokenStore.set(r.access_token);
    setUser(r.user);
  }, []);

  const register = useCallback(async (email: string, full_name: string, password: string) => {
    const r = await api.post<{ access_token: string; user: User }>("/auth/register", { email, full_name, password });
    tokenStore.set(r.access_token);
    setUser(r.user);
  }, []);

  const loginWithGoogle = useCallback(async (credential: string) => {
    const r = await api.post<{ access_token: string; user: User }>("/auth/google", { credential });
    tokenStore.set(r.access_token);
    setUser(r.user);
    return r.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } catch {
      /* token may already be invalid */
    }
    googleSignOut();
    clear();
  }, [clear]);

  const can = useCallback((min: Role) => !!user && RANK[user.role] >= RANK[min], [user]);

  const value = useMemo(() => ({ user, loading, login, register, loginWithGoogle, logout, refresh, can }),
    [user, loading, login, register, loginWithGoogle, logout, refresh, can]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
