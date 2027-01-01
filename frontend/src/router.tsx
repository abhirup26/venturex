import { lazy, Suspense, useCallback, useEffect, useState, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { createBrowserRouter, Navigate, RouterProvider, useLocation } from "react-router-dom";

import { LoginIntro } from "@/components/auth/LoginIntro";
import { CustomerDirFiltersProvider } from "@/context/CustomerDirFilters";
import { AuthProvider } from "@/context/AuthContext";
import { useAuth } from "@/context/auth-context";
import { Layout } from "@/layouts/Layout";
import {
  armStartupLoginSkip,
  clearStartupLoginSkip,
  shouldShowIntro,
} from "@/lib/intro";
import { canAccessPage } from "@/lib/permissions";

// Route-level code splitting: each page is a separate chunk, loaded on demand.
const OverviewPage = lazy(() =>
  import("@/pages/OverviewPage").then((m) => ({ default: m.OverviewPage }))
);
const RevenuePage = lazy(() =>
  import("@/pages/RevenuePage").then((m) => ({ default: m.RevenuePage }))
);
const CustomersPage = lazy(() =>
  import("@/pages/CustomersPage").then((m) => ({ default: m.CustomersPage }))
);
const ProductsPage = lazy(() =>
  import("@/pages/ProductsPage").then((m) => ({ default: m.ProductsPage }))
);
const MarketingPage = lazy(() =>
  import("@/pages/MarketingPage").then((m) => ({ default: m.MarketingPage }))
);
const FinancialPage = lazy(() =>
  import("@/pages/FinancialPage").then((m) => ({ default: m.FinancialPage }))
);
const BusinessIntelligencePage = lazy(() =>
  import("@/pages/BusinessIntelligencePage").then((m) => ({
    default: m.BusinessIntelligencePage,
  }))
);
const DecisionIntelligencePage = lazy(() =>
  import("@/pages/DecisionIntelligencePage").then((m) => ({
    default: m.DecisionIntelligencePage,
  }))
);
const PredictiveIntelligencePage = lazy(() =>
  import("@/pages/PredictiveIntelligencePage").then((m) => ({
    default: m.PredictiveIntelligencePage,
  }))
);
const EnterpriseIntelligencePage = lazy(() => import("@/pages/EnterpriseIntelligencePage"));
const ExpansionPage = lazy(() =>
  import("@/pages/ExpansionPage").then((m) => ({ default: m.ExpansionPage }))
);
const RecommendationsPage = lazy(() =>
  import("@/pages/RecommendationsPage").then((m) => ({ default: m.RecommendationsPage }))
);
const DataIntelligencePage = lazy(() => import("@/pages/DataIntelligencePage"));
const ReportsPage = lazy(() =>
  import("@/pages/ReportsPage").then((m) => ({ default: m.ReportsPage }))
);
const SettingsPage = lazy(() =>
  import("@/pages/SettingsPage").then((m) => ({ default: m.SettingsPage }))
);
const ProductCostsPage = lazy(() => import("@/pages/ProductCostsPage"));
const SchedulerPage = lazy(() => import("@/pages/SchedulerPage"));
const SystemStatusPage = lazy(() => import("@/pages/SystemStatusPage"));
const AIAssistantPage = lazy(() => import("@/pages/AIAssistantPage"));
const AnomaliesPage = lazy(() => import("@/pages/AnomaliesPage"));
const AuditLogsPage = lazy(() => import("@/pages/AuditLogsPage"));
const BackupManagementPage = lazy(() => import("@/pages/BackupManagementPage"));
const UserManagementPage = lazy(() => import("@/pages/UserManagementPage"));
const LoginPage = lazy(() => import("@/pages/LoginPage"));
const SignupPage = lazy(() => import("@/pages/SignupPage"));
const NotFoundPage = lazy(() =>
  import("@/pages/NotFoundPage").then((m) => ({ default: m.NotFoundPage }))
);
const AccessDeniedPage = lazy(() =>
  import("@/pages/AccessDeniedPage").then((m) => ({ default: m.AccessDeniedPage }))
);

function PageFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex min-h-[320px] flex-1 items-center justify-center"
    >
      <Loader2 size={22} className="animate-spin text-blue-600" aria-hidden="true" />
      <span className="sr-only">Loading page…</span>
    </div>
  );
}

function page(node: ReactNode) {
  return <Suspense fallback={<PageFallback />}>{node}</Suspense>;
}

function RequireAuth({ children }: { children: ReactNode }) {
  const location = useLocation();
  const { isAuthenticated } = useAuth();
  // A protected page is shown, so a later sign-out must play the intro again
  // before the sign-in page. A redirect to /login keeps the flag, so the
  // sign-in page does not repeat the app-open intro.
  useEffect(() => {
    if (isAuthenticated) clearStartupLoginSkip();
  }, [isAuthenticated]);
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
  if (!canAccessPage(user, location.pathname)) return page(<AccessDeniedPage />);
  return <>{children}</>;
}

const router = createBrowserRouter([
  { path: "/login", element: page(<LoginPage />) },
  { path: "/signup", element: page(<SignupPage />) },
  {
    path: "/access-denied",
    element: (
      <RequireAuth>
        {page(<AccessDeniedPage />)}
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
      { index: true, element: page(<OverviewPage />) },
      { path: "overview", element: <Navigate to="/" replace /> },
      { path: "revenue", element: page(<RevenuePage />) },
      {
        path: "customers",
        element: page(
          <CustomerDirFiltersProvider>
            <CustomersPage />
          </CustomerDirFiltersProvider>
        ),
      },
      { path: "products", element: page(<ProductsPage />) },
      { path: "marketing", element: page(<MarketingPage />) },
      { path: "financial", element: page(<FinancialPage />) },
      { path: "business-intelligence", element: page(<BusinessIntelligencePage />) },
      { path: "decision-intelligence", element: page(<DecisionIntelligencePage />) },
      { path: "predictive-intelligence", element: page(<PredictiveIntelligencePage />) },
      { path: "enterprise-intelligence", element: page(<EnterpriseIntelligencePage />) },
      { path: "expansion", element: page(<ExpansionPage />) },
      { path: "recommendations", element: page(<RecommendationsPage />) },
      { path: "data-intelligence", element: page(<DataIntelligencePage />) },
      { path: "reports", element: page(<ReportsPage />) },
      { path: "settings", element: page(<SettingsPage />) },
      { path: "product-costs", element: page(<ProductCostsPage />) },
      { path: "scheduler", element: page(<SchedulerPage />) },
      { path: "system-status", element: page(<SystemStatusPage />) },
      { path: "ai-assistant", element: page(<AIAssistantPage />) },
      { path: "anomalies", element: page(<AnomaliesPage />) },
      { path: "audit-logs", element: page(<AuditLogsPage />) },
      { path: "backups", element: page(<BackupManagementPage />) },
      { path: "users", element: page(<UserManagementPage />) },
      { path: "*", element: page(<NotFoundPage />) },
    ],
  },
]);

export function AppRouter() {
  // The welcome intro plays before anything else each time the site opens.
  // After it ends the routes open: the dashboard when signed in, the sign-in
  // page otherwise.
  const [showWelcome, setShowWelcome] = useState(() => shouldShowIntro());
  const finishWelcome = useCallback(() => {
    armStartupLoginSkip();
    setShowWelcome(false);
  }, []);

  if (showWelcome) {
    return <LoginIntro onDone={finishWelcome} />;
  }

  return (
    <AuthProvider>
      <RouterProvider router={router} />
    </AuthProvider>
  );
}
