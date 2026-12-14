import { createBrowserRouter, Navigate, RouterProvider } from "react-router-dom";

import { CustomerDirFiltersProvider } from "@/context/CustomerDirFilters";
import { Layout } from "@/layouts/Layout";
import { CustomersPage } from "@/pages/CustomersPage";
import { ExpansionPage } from "@/pages/ExpansionPage";
import { FinancialPage } from "@/pages/FinancialPage";
import { MarketingPage } from "@/pages/MarketingPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { ProductsPage } from "@/pages/ProductsPage";
import { RecommendationsPage } from "@/pages/RecommendationsPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { RevenuePage } from "@/pages/RevenuePage";
import { SettingsPage } from "@/pages/SettingsPage";

export const router = createBrowserRouter(
  [
    {
      path: "/",
      element: <Layout />,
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
        { path: "expansion", element: <ExpansionPage /> },
        { path: "recommendations", element: <RecommendationsPage /> },
        { path: "reports", element: <ReportsPage /> },
        { path: "settings", element: <SettingsPage /> },
        { path: "*", element: <NotFoundPage /> },
      ],
    },
  ]
);

export function AppRouter() {
  return <RouterProvider router={router} future={{ v7_startTransition: true }} />;
}
