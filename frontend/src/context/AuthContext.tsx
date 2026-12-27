import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import type { UserItem } from "@/types/auth";
import { clearSession, loadUser, saveUser } from "@/services/auth";
import { http } from "@/services/api";
import {
  canDeleteProductCosts,
  canDeleteReports,
  canEditIntelligenceSettings,
  canGenerateReports,
  canManageBackups,
  canManageProductCosts,
  canManageScheduler,
  canManageSettings,
  canManageUsers,
  canUploadMarketData,
  canWriteWorkspace,
} from "@/lib/permissions";

interface AuthContextValue {
  user: UserItem | null;
  isAuthenticated: boolean;
  isSuperAdmin: boolean;
  isAdmin: boolean;
  isManager: boolean;
  isAnalyst: boolean;
  canViewAnalytics: boolean;
  canCreateReports: boolean;
  canWrite: boolean;
  canManageUsers: boolean;
  canManageBackups: boolean;
  canManageScheduler: boolean;
  canManageProductCosts: boolean;
  canDeleteProductCosts: boolean;
  canDeleteReports: boolean;
  canEditIntelligenceSettings: boolean;
  canUploadMarketData: boolean;
  canManageSettings: boolean;
  signIn: (user: UserItem) => void;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserItem | null>(() => loadUser());
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let cancelled = false;

    // Confirm the cached account against the backend, so the role, the
    // capability flags and the page rules always come from the server.
    async function refreshFromBackend() {
      try {
        const response = await http.get("/auth/me");
        const payload = response?.data?.data as
          | {
              user?: UserItem | null;
              permissions?: Record<string, boolean>;
              page_access?: Record<string, string[]>;
            }
          | undefined;
        if (cancelled || !payload) return;
        if (payload.user) {
          const merged: UserItem = {
            ...payload.user,
            permissions: payload.permissions ?? payload.user.permissions,
            page_access: payload.page_access ?? payload.user.page_access,
          };
          saveUser(merged);
          setUser(merged);
        } else if (payload.user === null) {
          clearSession();
          setUser(null);
        }
      } catch {
        // Keep the cached user when the backend cannot be reached. A 401
        // response triggers the unauthorized listener below and clears it.
      } finally {
        if (!cancelled) setReady(true);
      }
    }

    function handleUnauthorized() {
      clearSession();
      setUser(null);
    }

    function handleStorage() {
      setUser(loadUser());
    }

    void refreshFromBackend();
    window.addEventListener("venturex:unauthorized", handleUnauthorized);
    window.addEventListener("storage", handleStorage);
    return () => {
      cancelled = true;
      window.removeEventListener("venturex:unauthorized", handleUnauthorized);
      window.removeEventListener("storage", handleStorage);
    };
  }, []);

  const signIn = useCallback((nextUser: UserItem) => {
    saveUser(nextUser);
    setUser(nextUser);
  }, []);

  const signOut = useCallback(async () => {
    try {
      await http.post("/auth/logout");
    } catch {
      // The local session still has to be cleared when the server session ended.
    } finally {
      clearSession();
      setUser(null);
    }
  }, []);

  const value = useMemo<AuthContextValue>(() => {
    const role = user?.role;
    const isSuperAdmin = role === "super_admin";
    const isAdmin = role === "admin" || isSuperAdmin;
    const isManager = role === "business_manager" || isAdmin;
    const isAnalyst = role === "analyst" || isManager;

    return {
      user: user ?? null,
      isAuthenticated: Boolean(user),
      isSuperAdmin,
      isAdmin,
      isManager,
      isAnalyst,
      canViewAnalytics: Boolean(user),
      canCreateReports: canGenerateReports(user),
      canWrite: canWriteWorkspace(user),
      canManageUsers: canManageUsers(user),
      canManageBackups: canManageBackups(user),
      canManageScheduler: canManageScheduler(user),
      canManageProductCosts: canManageProductCosts(user),
      canDeleteProductCosts: canDeleteProductCosts(user),
      canDeleteReports: canDeleteReports(user),
      canEditIntelligenceSettings: canEditIntelligenceSettings(user),
      canUploadMarketData: canUploadMarketData(user),
      canManageSettings: canManageSettings(user),
      signIn,
      signOut,
    };
  }, [user, signIn, signOut]);

  if (!ready) {
    return <div className="min-h-screen bg-canvas" aria-label="Loading your session" />;
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

function useAuthUnsafe(): AuthContextValue | null {
  return useContext(AuthContext);
}

export function useAuth(): AuthContextValue {
  const context = useAuthUnsafe();
  // Pages mounted outside the router (isolated tests) fall back to the
  // no-session value instead of crashing the whole render.
  return context ?? anonymousAuth;
}

const anonymousAuth: AuthContextValue = {
  user: null,
  isAuthenticated: false,
  isSuperAdmin: false,
  isAdmin: false,
  isManager: false,
  isAnalyst: false,
  canViewAnalytics: false,
  canCreateReports: false,
  canWrite: false,
  canManageUsers: false,
  canManageBackups: false,
  canManageScheduler: false,
  canManageProductCosts: false,
  canDeleteProductCosts: false,
  canDeleteReports: false,
  canEditIntelligenceSettings: false,
  canUploadMarketData: false,
  canManageSettings: false,
  signIn: () => undefined,
  signOut: async () => undefined,
};
