"use client";

import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, getStoredToken, setStoredToken } from "./api";

export interface UserIdentity {
  user_id: string;
  email: string;
  full_name: string;
  tenant_id: string;
  tenant_name: string;
  department: string;
  job_title: string;
  roles: string[];
  groups: string[];
  clearance_level: number;
  is_external: boolean;
  can_manage_iam: boolean;
  can_view_audit: boolean;
  policy_version: number;
}

export interface DemoAccount {
  user_id: string;
  email: string;
  full_name: string;
  tenant_id: string;
  tenant_name: string;
  department: string;
  job_title: string;
  roles: string[];
  clearance_level: number;
  is_external: boolean;
}

interface AuthContextValue {
  user: UserIdentity | null;
  demoAccounts: DemoAccount[];
  loading: boolean;
  theme: "dark" | "light";
  toggleTheme: () => void;
  login: (email: string, password: string) => Promise<void>;
  switchDemoIdentity: (userId: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserIdentity | null>(null);
  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[]>([]);
  const [loading, setLoading] = useState(true);
  const [theme, setTheme] = useState<"dark" | "light">("dark");

  useEffect(() => {
    const saved = window.localStorage.getItem("vaultrag_theme");
    const initial = saved === "light" ? "light" : "dark";
    setTheme(initial);
    document.documentElement.classList.toggle("dark", initial === "dark");
  }, []);

  const toggleTheme = useCallback(() => {
    setTheme((prev) => {
      const next = prev === "dark" ? "light" : "dark";
      window.localStorage.setItem("vaultrag_theme", next);
      document.documentElement.classList.toggle("dark", next === "dark");
      return next;
    });
  }, []);

  const refreshUser = useCallback(async () => {
    try {
      const me = await apiFetch<UserIdentity>("/api/v1/auth/me");
      setUser(me);
    } catch {
      setUser(null);
      setStoredToken(null);
    }
  }, []);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const demos = await apiFetch<{ demo_mode: boolean; accounts: DemoAccount[] }>(
          "/api/v1/auth/demo-accounts"
        );
        if (active) setDemoAccounts(demos.accounts || []);
        const token = getStoredToken();
        if (token) {
          const me = await apiFetch<UserIdentity>("/api/v1/auth/me");
          if (active) setUser(me);
        } else if (demos.demo_mode && demos.accounts?.length) {
          // Auto-select Executive demo identity ONLY in synthetic demo mode for instant preview.
          const def = demos.accounts.find((a) => a.user_id === "usr_super_admin") || demos.accounts[0];
          const res = await apiFetch<{ access_token: string; user: UserIdentity }>(
            "/api/v1/auth/demo-switch",
            { method: "POST", body: JSON.stringify({ user_id: def.user_id }) }
          );
          setStoredToken(res.access_token);
          if (active) setUser(res.user);
        }
      } catch {
        if (active) setUser(null);
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => {
      active = false;
    };
  }, []);

  const login = useCallback(async (email: string, password: string) => {
    const res = await apiFetch<{ access_token: string; user: UserIdentity }>(
      "/api/v1/auth/login",
      { method: "POST", body: JSON.stringify({ email, password }) }
    );
    setStoredToken(res.access_token);
    setUser(res.user);
  }, []);

  const switchDemoIdentity = useCallback(async (userId: string) => {
    const res = await apiFetch<{ access_token: string; user: UserIdentity }>(
      "/api/v1/auth/demo-switch",
      { method: "POST", body: JSON.stringify({ user_id: userId }) }
    );
    setStoredToken(res.access_token);
    setUser(res.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      await apiFetch("/api/v1/auth/logout", { method: "POST" });
    } catch {
      /* ignore */
    }
    setStoredToken(null);
    setUser(null);
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        demoAccounts,
        loading,
        theme,
        toggleTheme,
        login,
        switchDemoIdentity,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
