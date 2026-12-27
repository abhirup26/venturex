import { createContext, useContext } from "react";

import type { UserItem } from "@/types/auth";

export interface AuthContextValue {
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

export const AuthContext = createContext<AuthContextValue | null>(null);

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

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  // Pages mounted outside the router (isolated tests) fall back to the
  // no-session value instead of crashing the whole render.
  return context ?? anonymousAuth;
}
