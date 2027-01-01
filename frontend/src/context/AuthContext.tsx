import { useCallback, useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";

import { AuthContext, type AuthContextValue } from "@/context/auth-context";

import type { UserItem } from "@/types/auth";
import {
  clearSession,
  clearSignedOutMark,
  loadUser,
  markSignedOut,
  saveUser,
  signedOutRecently,
} from "@/services/auth";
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
          if (signedOutRecently()) {
            // This tab signed out, but the cookie is still valid because the
            // server did not get the end-session request yet. Keep the tab
            // signed out and revoke the cookie instead of signing back in.
            clearSession();
            setUser(null);
            void http.post("/auth/logout").catch(() => undefined);
            return;
          }
          const merged: UserItem = {
            ...payload.user,
            permissions: payload.permissions ?? payload.user.permissions,
            page_access: payload.page_access ?? payload.user.page_access,
          };
          saveUser(merged);
          setUser(merged);
        } else if (payload.user === null) {
          clearSignedOutMark();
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
    clearSignedOutMark();
    saveUser(nextUser);
    setUser(nextUser);
  }, []);

  const signOut = useCallback(async () => {
    // Sign out locally first. A sleeping trial server can take a minute to
    // wake, and the user must not wait on it to leave the workspace.
    clearSession();
    markSignedOut();
    setUser(null);
    // Revoke the server session in the background. The answer clears the
    // HttpOnly cookie; clear the mark only when that answer arrives.
    void http.post("/auth/logout").then(
      () => clearSignedOutMark(),
      () => undefined
    );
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
