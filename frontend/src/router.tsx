import type { ReactNode } from "react";
import { createBrowserRouter, Navigate, RouterProvider, useLocation } from "react-router-dom";

import { CustomerDirFiltersProvider } from "@/context/CustomerDirFilters";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { Layout } from "@/layouts/Layout";
import { CustomersPage } from "@/pages/CustomersPage";
import { ExpansionPage } from "@/pages/ExpansionPage";
import { BusinessIntelligencePage } from "@/pages/BusinessIntelligencePage";
import { DecisionIntelligencePage } from "@/pages/DecisionIntelligencePage";
import { PredictiveIntelligencePage } from "@/pages/PredictiveIntelligencePage";
import EnterpriseIntelligencePage from "@/pages/EnterpriseIntelligencePage";
import { FinancialPage } from "@/pages/FinancialPage";
import { MarketingPage } from "@/pages/MarketingPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { AccessDeniedPage } from "@/pages/AccessDeniedPage";
import { OverviewPage } from "@/pages/OverviewPage";
import AIAssistantPage from "@/pages/AIAssistantPage";
import AnomaliesPage from "@/pages/AnomaliesPage";
import AuditLogsPage from "@/pages/AuditLogsPage";
import BackupManagementPage from "@/pages/BackupManagementPage";
import UserManagementPage from "@/pages/UserManagementPage";
import LoginPage from "@/pages/LoginPage";
import ProductCostsPage from "@/pages/ProductCostsPage";
import SchedulerPage from "@/pages/SchedulerPage";
import SystemStatusPage from "@/pages/SystemStatusPage";
import { ProductsPage } from "@/pages/ProductsPage";
import { RecommendationsPage } from "@/pages/RecommendationsPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { RevenuePage } from "@/pages/RevenuePage";
import { SettingsPage } from "@/pages/SettingsPage";
import { canAccessPage } from "@/lib/permissions";

function RequireAuth({ children }: { children: ReactNode }) {
  const location = useLocation();
  const { isAuthenticated } = useAuth();
  if (!isAuthenticated) {
    return (
      <Navigate
        to="/login"
        replace
        state={{ from: `${location.pathname}${location.search}` }}
      />
    );
  }
  return <>{children}</>;
}

/**
 * Guard used for every protected page. It reads the current pathname so one
 * rule set decides access for all routes, including nested URLs.
 */
function RequirePageAccess({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const location = useLocation();

  if (!user) return <Navigate to="/login" replace />;
  if (!canAccessPage(user, location.pathname)) return <AccessDeniedPage />;
  return <>{children}</>;
}

export const router = createBrowserRouter([
  { path: "/login", element: <LoginPage /> },
  {
    path: "/access-denied",
    element: (
      <RequireAuth>
        <AccessDeniedPage />
      </RequireAuth>
    ),
  },
  {
    path: "/",
    element: (
      <RequireAuth>
        <RequirePageAccess>
          <Layout />
        </RequirePageAccess>
      </RequireAuth>
    ),
    children: [
      { index: true, element: <OverviewPage /> },
      { path: "overview", element: <Navigate to="/" replace /> },
      { path: "revenue", element: <RevenuePage /> },
      {
        path: "customers",
        element: (
          <CustomerDirFiltersProvider>
            <CustomersPage />
          </CustomerDirFiltersProvider>
        ),
      },
      { path: "products", element: <ProductsPage /> },
      { path: "marketing", element: <MarketingPage /> },
      { path: "financial", element: <FinancialPage /> },
      { path: "business-intelligence", element: <BusinessIntelligencePage /> },
      { path: "decision-intelligence", element: <DecisionIntelligencePage /> },
      { path: "predictive-intelligence", element: <PredictiveIntelligencePage /> },
      { path: "enterprise-intelligence", element: <EnterpriseIntelligencePage /> },
      { path: "expansion", element: <ExpansionPage /> },
      { path: "recommendations", element: <RecommendationsPage /> },
      { path: "reports", element: <ReportsPage /> },
      { path: "settings", element: <SettingsPage /> },
      { path: "product-costs", element: <ProductCostsPage /> },
      { path: "scheduler", element: <SchedulerPage /> },
      { path: "system-status", element: <SystemStatusPage /> },
      { path: "ai-assistant", element: <AIAssistantPage /> },
      { path: "anomalies", element: <AnomaliesPage /> },
      { path: "audit-logs", element: <AuditLogsPage /> },
      { path: "backups", element: <BackupManagementPage /> },
      { path: "users", element: <UserManagementPage /> },
      { path: "*", element: <NotFoundPage /> },
    ],
  },
]);

export function AppRouter() {
  return (
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  );
}
