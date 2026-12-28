import {
  BarChart3,
  BrainCircuit,
  Database,
  DollarSign,
  FileSpreadsheet,
  LayoutDashboard,
  Lightbulb,
  MapPin,
  Package,
  Settings,
  Shield,
  Sparkles,
  Target,
  Tag,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

import type { Role, UserItem } from "@/types/auth";
import {
  ANALYST_ROLES,
  ADMIN_ROLES,
  MANAGER_ROLES,
  hasRole,
} from "@/lib/permissions";

export interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
  /** Roles that may see this entry. Defaults to everyone signed in. */
  roles?: readonly Role[];
}

export const NAV_ITEMS: NavItem[] = [
  { path: "/", label: "Overview", icon: LayoutDashboard },
  { path: "/revenue", label: "Revenue Analytics", icon: DollarSign },
  { path: "/customers", label: "Customer Intelligence", icon: Users },
  { path: "/products", label: "Product Performance", icon: Package },
  { path: "/marketing", label: "Marketing & Discounts", icon: Tag },
  { path: "/financial", label: "Financial Analysis", icon: BarChart3 },
  {
    path: "/business-intelligence",
    label: "Business Intelligence",
    icon: BrainCircuit,
  },
  {
    path: "/decision-intelligence",
    label: "Decision Intelligence",
    icon: Target,
  },
  {
    path: "/predictive-intelligence",
    label: "Predictive Intelligence",
    icon: Sparkles,
  },
  {
    path: "/enterprise-intelligence",
    label: "Enterprise Intelligence",
    icon: Target,
  },
  { path: "/expansion", label: "Market Expansion", icon: MapPin },
  {
    path: "/recommendations",
    label: "Business Recommendations",
    icon: Lightbulb,
  },
  {
    path: "/data-intelligence",
    label: "Data Intelligence",
    icon: Database,
    roles: ANALYST_ROLES,
  },
  { path: "/reports", label: "Reports & Export", icon: FileSpreadsheet },
  { path: "/settings", label: "Settings", icon: Settings, roles: MANAGER_ROLES },
  {
    path: "/product-costs",
    label: "Product Costs",
    icon: Package,
    roles: ANALYST_ROLES,
  },
  { path: "/audit-logs", label: "Audit Logs", icon: Shield, roles: ADMIN_ROLES },
  { path: "/backups", label: "Backups", icon: FileSpreadsheet, roles: ADMIN_ROLES },
  { path: "/users", label: "User Management", icon: Users, roles: ADMIN_ROLES },
  {
    path: "/ai-assistant",
    label: "Business AI Assistant",
    icon: Sparkles,
    roles: ANALYST_ROLES,
  },
  {
    path: "/anomalies",
    label: "Business Anomalies",
    icon: Target,
    roles: ANALYST_ROLES,
  },
  { path: "/scheduler", label: "Report Scheduler", icon: FileSpreadsheet, roles: ADMIN_ROLES },
  { path: "/system-status", label: "System Status", icon: Database, roles: ADMIN_ROLES },
];

export function visibleNavItems(user: UserItem | null): NavItem[] {
  if (!user) return [];
  return NAV_ITEMS.filter(
    (item) => !item.roles || hasRole(user, item.roles as readonly Role[])
  );
}

export const ADMIN_ONLY_NAV_PATHS = ["/users", "/audit-logs", "/backups", "/scheduler", "/system-status"];

export function titleForPath(pathname: string): string {
  const match = NAV_ITEMS.find((item) =>
    item.path === "/" ? pathname === "/" : pathname.startsWith(item.path)
  );
  if (match) return match.label;
  const extras: Record<string, string> = {
    "/login": "Login",
    "/access-denied": "Access denied",
  };
  return extras[pathname] ?? "Not found";
}