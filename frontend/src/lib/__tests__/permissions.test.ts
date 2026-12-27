import { describe, expect, it } from "vitest";

import type { UserItem } from "@/types/auth";
import {
  ADMIN_ROLES,
  ANALYST_ROLES,
  canAccessPage,
  canDeleteProductCosts,
  canDeleteReports,
  canEditIntelligenceSettings,
  canManageProductCosts,
  canManageScheduler,
  canManageSettings,
  canManageUsers,
  canUploadMarketData,
  canWriteWorkspace,
  routeAccess,
} from "@/lib/permissions";
import { visibleNavItems } from "@/lib/navigation";

function user(role: UserItem["role"], username = "u"): UserItem {
  return { id: 1, username, role };
}

const ALL_ROLES: UserItem["role"][] = [
  "viewer",
  "analyst",
  "business_manager",
  "admin",
  "super_admin",
];

describe("write permissions", () => {
  it("allows every role except viewer to write", () => {
    for (const role of ALL_ROLES as UserItem["role"][]) {
      if (role === "viewer") continue;
      expect(canWriteWorkspace(user(role))).toBe(true);
    }
    expect(canWriteWorkspace(user("viewer"))).toBe(false);
  });

  it("lets analysts and above upload market data", () => {
    for (const role of ANALYST_ROLES) expect(canUploadMarketData(user(role))).toBe(true);
    expect(canUploadMarketData(user("viewer"))).toBe(false);
  });

  it("lets managers and above manage product costs", () => {
    for (const role of ["business_manager", "admin", "super_admin"] as UserItem["role"][]) {
      expect(canManageProductCosts(user(role))).toBe(true);
    }
    expect(canManageProductCosts(user("analyst"))).toBe(false);
    expect(canManageProductCosts(user("viewer"))).toBe(false);
  });

  it("lets only admins delete cost entries and reports", () => {
    expect(canDeleteProductCosts(user("admin"))).toBe(true);
    expect(canDeleteProductCosts(user("super_admin"))).toBe(true);
    expect(canDeleteProductCosts(user("business_manager"))).toBe(false);
    expect(canDeleteProductCosts(user("analyst"))).toBe(false);
    expect(canDeleteReports(user("admin"))).toBe(true);
    expect(canDeleteReports(user("viewer"))).toBe(false);
  });

  it("keeps account and backup management admin-only", () => {
    for (const role of ADMIN_ROLES) {
      expect(canManageUsers(user(role))).toBe(true);
      expect(canManageScheduler(user(role))).toBe(true);
    }
    expect(canManageUsers(user("business_manager"))).toBe(false);
    expect(canManageScheduler(user("analyst"))).toBe(false);
  });

  it("lets managers and above edit intelligence settings", () => {
    expect(canEditIntelligenceSettings(user("business_manager"))).toBe(true);
    expect(canEditIntelligenceSettings(user("admin"))).toBe(true);
    expect(canEditIntelligenceSettings(user("analyst"))).toBe(false);
  });
});

describe("backend-provided permissions", () => {
  it("uses the capability flags sent by the backend over the local role rules", () => {
    const analystWithBackendFlags: UserItem = {
      id: 9,
      username: "analyst",
      role: "analyst",
      permissions: { "settings.write": true, "users.manage": false },
    };
    expect(canManageSettings(analystWithBackendFlags)).toBe(true);
    expect(canManageUsers(analystWithBackendFlags)).toBe(false);
    expect(canDeleteProductCosts(analystWithBackendFlags)).toBe(false);
  });

  it("uses the page rules sent by the backend when they are present", () => {
    const adminWithFlags: UserItem = {
      id: 10,
      username: "admin",
      role: "admin",
      page_access: { "/users": ["admin", "super_admin"], "/anomalies": ["analyst", "admin"] },
    };
    expect(canAccessPage(adminWithFlags, "/users/42")).toBe(true);
    expect(canAccessPage(adminWithFlags, "/anomalies")).toBe(true);

    const viewerWithFlags: UserItem = {
      id: 11,
      username: "viewer",
      role: "viewer",
      page_access: { "/users": ["admin", "super_admin"] },
    };
    expect(canAccessPage(viewerWithFlags, "/users")).toBe(false);
    expect(canAccessPage(viewerWithFlags, "/revenue")).toBe(true);
  });
});

describe("page access", () => {
  const adminPages = ["/users", "/audit-logs", "/backups", "/scheduler", "/system-status"];
  const analystPages = ["/ai-assistant", "/anomalies"];
  const publicPages = ["/", "/revenue", "/customers", "/products", "/reports", "/settings"];

  it("allows analytics pages for every signed-in role", () => {
    for (const role of ALL_ROLES) {
      for (const path of publicPages) expect(canAccessPage(user(role), path)).toBe(true);
    }
  });

  it("denies admin pages to viewers and analysts", () => {
    for (const role of ["viewer", "analyst"] as UserItem["role"][]) {
      for (const path of adminPages) {
        expect(routeAccess(user(role), path)).toBe("/access-denied");
        expect(canAccessPage(user(role), path)).toBe(false);
      }
    }
  });

  it("allows admin pages for admins and super admins", () => {
    for (const role of ADMIN_ROLES) {
      for (const path of adminPages) expect(canAccessPage(user(role), path)).toBe(true);
    }
  });

  it("denies analyst-only pages to viewers", () => {
    expect(canAccessPage(user("viewer"), "/ai-assistant")).toBe(false);
    expect(canAccessPage(user("viewer"), "/anomalies")).toBe(false);
  });

  it("allows analyst pages for analysts and above", () => {
    for (const role of ANALYST_ROLES) {
      for (const path of analystPages) expect(canAccessPage(user(role), path)).toBe(true);
    }
  });

  it("falls back to login when there is no user", () => {
    expect(routeAccess(null, "/revenue")).toBe("/login");
    expect(canAccessPage(null, "/revenue")).toBe(false);
  });

  it("treats nested paths under an admin page as admin-only", () => {
    expect(canAccessPage(user("viewer"), "/users/42")).toBe(false);
    expect(canAccessPage(user("admin"), "/users/42")).toBe(true);
  });
});

describe("navigation visibility", () => {
  it("shows every page to a super admin", () => {
    const paths = visibleNavItems(user("super_admin")).map((item) => item.path);
    expect(paths).toContain("/users");
    expect(paths).toContain("/audit-logs");
    expect(paths).toContain("/scheduler");
    expect(paths).toContain("/settings");
    expect(paths).toContain("/product-costs");
    expect(paths.length).toBeGreaterThanOrEqual(20);
  });

  it("hides administrative pages from analysts but keeps product costs", () => {
    const paths = visibleNavItems(user("analyst")).map((item) => item.path);
    expect(paths).toContain("/product-costs");
    expect(paths).toContain("/ai-assistant");
    for (const hidden of ["/users", "/audit-logs", "/backups", "/scheduler", "/system-status"]) {
      expect(paths).not.toContain(hidden);
    }
  });

  it("hides settings, product costs and analyst pages from viewers", () => {
    const paths = visibleNavItems(user("viewer")).map((item) => item.path);
    expect(paths).toContain("/revenue");
    expect(paths).toContain("/reports");
    for (const hidden of ["/settings", "/product-costs", "/ai-assistant", "/anomalies", "/users"]) {
      expect(paths).not.toContain(hidden);
    }
  });

  it("hides admin pages from managers but shows settings and product costs", () => {
    const paths = visibleNavItems(user("business_manager")).map((item) => item.path);
    expect(paths).toContain("/settings");
    expect(paths).toContain("/product-costs");
    for (const hidden of ["/users", "/audit-logs", "/backups", "/scheduler"]) {
      expect(paths).not.toContain(hidden);
    }
  });
});