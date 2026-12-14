import {
  BarChart3,
  DollarSign,
  FileSpreadsheet,
  LayoutDashboard,
  Lightbulb,
  MapPin,
  Package,
  Settings,
  Tag,
  Users,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";

export interface NavItem {
  path: string;
  label: string;
  icon: LucideIcon;
}

export const NAV_ITEMS: NavItem[] = [
  { path: "/", label: "Overview", icon: LayoutDashboard },
  { path: "/revenue", label: "Revenue Analytics", icon: DollarSign },
  { path: "/customers", label: "Customer Intelligence", icon: Users },
  { path: "/products", label: "Product Performance", icon: Package },
  { path: "/marketing", label: "Marketing & Discounts", icon: Tag },
  { path: "/financial", label: "Financial Analysis", icon: BarChart3 },
  { path: "/expansion", label: "Market Expansion", icon: MapPin },
  { path: "/recommendations", label: "Business Recommendations", icon: Lightbulb },
  { path: "/reports", label: "Reports & Export", icon: FileSpreadsheet },
  { path: "/settings", label: "Settings", icon: Settings },
];

export function titleForPath(pathname: string): string {
  const match = NAV_ITEMS.find((item) =>
    item.path === "/" ? pathname === "/" : pathname.startsWith(item.path)
  );
  return match?.label ?? "Not found";
}
