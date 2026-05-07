"use client";

import { createContext, useContext, useEffect, useState, ReactNode } from "react";
import { User } from "@/lib/types";
import { getAccessToken, clearTokens } from "@/lib/auth";
import { api } from "@/lib/api";

interface AuthContextType {
  user: User | null;
  loading: boolean;
  logout: () => void;
  refreshUser: () => Promise<void>;
  /**
   * Returns true if the user can access the given (module, action). Superadmins
   * always pass; regular users pass when they hold any permission row matching
   * the tuple, regardless of scope.
   */
  hasPermission: (module: string, action: string) => boolean;
  /**
   * Returns null if the user has full / unscoped access (e.g. superadmin or a
   * permission row with scope=null). Returns [] if the user has no matching
   * permission. Otherwise returns the list of granted scope strings (e.g.
   * ["hpc"]). Used to filter and lock module-specific UI controls.
   */
  getScopes: (module: string, action: string) => string[] | null;
}

const AuthContext = createContext<AuthContextType>({
  user: null,
  loading: true,
  logout: () => {},
  refreshUser: async () => {},
  hasPermission: () => false,
  getScopes: () => [],
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  async function refreshUser() {
    const token = getAccessToken();
    if (!token) {
      setLoading(false);
      return;
    }
    try {
      const resp = await api.get("/api/auth/me");
      if (resp.ok) {
        setUser(await resp.json());
      } else {
        clearTokens();
        setUser(null);
      }
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refreshUser();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function logout() {
    clearTokens();
    setUser(null);
    window.location.href = "/login";
  }

  function hasPermission(module: string, action: string): boolean {
    if (!user) return false;
    if (user.is_superadmin) return true;
    return (user.permissions || []).some(
      (p) => p.module === module && p.action === action,
    );
  }

  function getScopes(module: string, action: string): string[] | null {
    if (!user) return [];
    if (user.is_superadmin) return null;
    const matches = (user.permissions || []).filter(
      (p) => p.module === module && p.action === action,
    );
    if (matches.length === 0) return [];
    if (matches.some((m) => m.scope === null)) return null;
    return matches.map((m) => m.scope as string);
  }

  return (
    <AuthContext.Provider
      value={{ user, loading, logout, refreshUser, hasPermission, getScopes }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
