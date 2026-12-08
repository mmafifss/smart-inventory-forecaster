import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  TOKEN_STORAGE_KEY,
  fetchCurrentUser,
  loginUser,
} from "../api/client";
import type { FeatureFlags, UserOut, UserRole } from "../types/api";

interface AuthContextValue {
  authEnabled: boolean;
  loading: boolean;
  user: UserOut | null;
  role: UserRole;
  canWrite: boolean;
  isAdmin: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({
  features,
  children,
}: {
  features: FeatureFlags | null;
  children: React.ReactNode;
}) {
  const authEnabled = Boolean(features?.auth_enabled);
  const [user, setUser] = useState<UserOut | null>(null);
  const [loading, setLoading] = useState<boolean>(true);

  const loadSession = useCallback(async () => {
    setLoading(true);
    try {
      const token = window.localStorage.getItem(TOKEN_STORAGE_KEY);
      if (authEnabled && !token) {
        setUser(null);
        return;
      }
      const me = await fetchCurrentUser();
      setUser(me);
    } catch {
      window.localStorage.removeItem(TOKEN_STORAGE_KEY);
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, [authEnabled]);

  useEffect(() => {
    if (features === null) return;
    loadSession();
  }, [features, loadSession]);

  useEffect(() => {
    const onUnauth = () => setUser(null);
    window.addEventListener("sdife:unauthorized", onUnauth);
    return () => window.removeEventListener("sdife:unauthorized", onUnauth);
  }, []);

  const login = useCallback(async (username: string, password: string) => {
    const res = await loginUser(username, password);
    window.localStorage.setItem(TOKEN_STORAGE_KEY, res.access_token);
    setUser(res.user);
  }, []);

  const logout = useCallback(() => {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
    setUser(null);
  }, []);

  const role: UserRole = user?.role ?? (authEnabled ? "VIEWER" : "ADMIN");
  const canWrite = role === "ADMIN" || role === "BUYER";
  const isAdmin = role === "ADMIN";

  return (
    <AuthContext.Provider
      value={{
        authEnabled,
        loading,
        user,
        role,
        canWrite,
        isAdmin,
        login,
        logout,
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
