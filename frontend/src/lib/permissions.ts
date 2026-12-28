// Single source of truth for role behaviour in the VentureX front end.
//
// The backend remains the authority: every write endpoint re-checks the role,
// so hiding a control here only improves the interface. This file only decides
// what the interface shows and which routes a role may open.
//
// Role ranks are used only for "admin and above" style rules. Rank numbers are
// ordering hints, not a replacement for the explicit lists below.

import type { UserItem } from "@/types/auth";

export type Role = UserItem["role"];

export const ROLE_LABELS: Record<Role, string> = {
  viewer: "Viewer",
  analyst: "Analyst",
  business_manager: "Business Manager",
  admin: "Admin",
  super_admin: "Super Admin",
};

export function roleLabel(role: Role | string | null | undefined): string {
  if (!role) return "Signed out";
  return ROLE_LABELS[role as Role] ?? String(role).replace(/_/g, " ");
}

export const ADMIN_ROLES: readonly Role[] = ["admin", "super_admin"];
export const MANAGER_ROLES: readonly Role[] = ["business_manager", "admin", "super_admin"];
export const ANALYST_ROLES: readonly Role[] = [
  "analyst",
  "business_manager",
  "admin",
  "super_admin",
];

export const ALL_ROLES: readonly Role[] = [
  "viewer",
  "analyst",
  "business_manager",
  "admin",
  "super_admin",
];

export function hasRole(
  user: UserItem | null,
  roles: readonly Role[]
): boolean {
  return Boolean(user && roles.includes(user.role as Role));
}

export function isSignedIn(user: UserItem | null): boolean {
  return Boolean(user);
}

/**
 * Resolve a capability from the backend flags when the session carries them.
 * The local fallback only runs for sessions saved before the backend sent
 * permissions, so the server stays the single authority for every new login.
 */
function backendCan(
  user: UserItem | null,
  capability: string,
  fallback: () => boolean
): boolean {
  const flag = user?.permissions?.[capability];
  return typeof flag === "boolean" ? flag : fallback();
}

// ---------------------------------------------------------------------------
// Write operations
// ---------------------------------------------------------------------------

/** Viewers may read data and use preview/calculation helpers, but not write. */
export function canWrite(user: UserItem | null): boolean {
  return backendCan(user, "analytics.write", () => Boolean(user && user.role !== "viewer"));
}

/** Report generation creates a report file. Every signed-in user may do this. */
export function canGenerateReports(user: UserItem | null): boolean {
  return backendCan(user, "reports.generate", () => isSignedIn(user));
}
/** Non-viewer roles may perform a write action; viewers are read-only. */
export function canWriteWorkspace(user: UserItem | null): boolean {
  return canWrite(user);
}

/** Deleting a saved report is an admin action. */
export function canDeleteReports(user: UserItem | null): boolean {
  return backendCan(user, "reports.delete", () => hasRole(user, ADMIN_ROLES));
}

// ---------------------------------------------------------------------------
// Administrative features
// ---------------------------------------------------------------------------

/** Account roles, listing users, deleting users. */
export function canManageUsers(user: UserItem | null): boolean {
  return backendCan(user, "users.manage", () => hasRole(user, ADMIN_ROLES));
}

/** Backups, restore, and reading the audit log. */
export function canManageBackups(user: UserItem | null): boolean {
  return backendCan(user, "backup.manage", () => hasRole(user, ADMIN_ROLES));
}

export function canReadAuditLogs(user: UserItem | null): boolean {
  return backendCan(user, "audit.read", () => hasRole(user, ADMIN_ROLES));
}

/** Creating, running and enabling/disabling report schedules. */
export function canManageScheduler(user: UserItem | null): boolean {
  return backendCan(user, "scheduler.manage", () => hasRole(user, ADMIN_ROLES));
}

/** Product cost entries: managers and admins add or update, admins delete. */
export function canManageProductCosts(user: UserItem | null): boolean {
  return backendCan(user, "product_costs.write", () => hasRole(user, MANAGER_ROLES));
}

export function canDeleteProductCosts(user: UserItem | null): boolean {
  return backendCan(user, "product_costs.delete", () => hasRole(user, ADMIN_ROLES));
}

/** Workspace settings. Managers and admins may change them. */
export function canManageSettings(user: UserItem | null): boolean {
  return backendCan(user, "settings.write", () => hasRole(user, MANAGER_ROLES));
}

/** Uploading market research (CSV/XLSX). Analysts and above. */
export function canUploadMarketData(user: UserItem | null): boolean {
  return backendCan(user, "market_data.upload", () => hasRole(user, ANALYST_ROLES));
}

/** Editing alert thresholds and other business intelligence settings. */
export function canEditIntelligenceSettings(user: UserItem | null): boolean {
  return backendCan(user, "settings.write", () => hasRole(user, MANAGER_ROLES));
}

// ---------------------------------------------------------------------------
// Page access
// ---------------------------------------------------------------------------

/** Pages that require an admin role. */
export const ADMIN_ONLY_PAGES: readonly string[] = ["/users", "/audit-logs", "/backups"];

/** Pages reserved for admins even though some of them only read data. */
export const ADMIN_ONLY_READ_PAGES: readonly string[] = [
  "/system-status",
  "/scheduler",
];

/** Pages that need an analytics or management role. */
export const ANALYST_ONLY_PAGES: readonly string[] = [
  "/ai-assistant",
  "/anomalies",
  "/data-intelligence",
];

export function isAdminOnlyPage(pathname: string): boolean {
  return ADMIN_ONLY_PAGES.some(
    (adminPath) => pathname === adminPath || pathname.startsWith(`${adminPath}/`)
  );
}

export function isAdminOnlyReadPage(pathname: string): boolean {
  return ADMIN_ONLY_READ_PAGES.some(
    (adminPath) => pathname === adminPath || pathname.startsWith(`${adminPath}/`)
  );
}

export function isAnalystOnlyPage(pathname: string): boolean {
  return ANALYST_ONLY_PAGES.some(
    (adminPath) => pathname === adminPath || pathname.startsWith(`${adminPath}/`)
  );
}

/**
 * Returns a redirect target when this role may not open the path, or null when
 * the page is allowed. Unknown roles fall back to the overview page.
 */
function backendPageAccess(
  user: UserItem,
  pathname: string
): boolean | null {
  const map = user.page_access;
  if (!map) return null;
  const prefixes = Object.keys(map).sort((a, b) => b.length - a.length);
  const match = prefixes.find(
    (prefix) => pathname === prefix || pathname.startsWith(`${prefix}/`)
  );
  if (!match) return true;
  return (map[match] ?? []).includes(user.role);
}

export function routeAccess(
  user: UserItem | null,
  pathname: string
): string | null {
  if (!user) return "/login";
  const fromBackend = backendPageAccess(user, pathname);
  if (fromBackend !== null) return fromBackend ? null : "/access-denied";
  if (isAdminOnlyPage(pathname) || isAdminOnlyReadPage(pathname)) {
    return hasRole(user, ADMIN_ROLES) ? null : "/access-denied";
  }
  if (isAnalystOnlyPage(pathname)) {
    return hasRole(user, ANALYST_ROLES) ? null : "/access-denied";
  }
  return null;
}

/** Full access check used by tests and by the route guard. */
export function canAccessPage(user: UserItem | null, pathname: string): boolean {
  if (!user) return false;
  if (pathname === "/login") return true;
  return routeAccess(user, pathname) === null;
}

export function filterByRole<T extends { path: string }>(
  items: readonly T[],
  user: UserItem | null
): T[] {
  if (!user) return [];
  return items.filter((item) => canAccessPage(user, item.path));
}