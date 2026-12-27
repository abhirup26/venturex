import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import EnterpriseIntelligencePage from "@/pages/EnterpriseIntelligencePage";
import {
  downloadEnterpriseComparisonCsv,
  fetchCommandCenter,
  fetchEnterpriseAlertConfig,
  fetchEnterpriseAlerts,
  fetchEnterpriseComparisons,
  fetchEnterpriseDecisions,
  fetchEnterpriseForecasts,
  runEnterpriseSimulation,
  saveEnterpriseAlertConfig,
} from "@/services/enterprise";
import { downloadReportFile, generateReport } from "@/services/reports";

vi.mock("@/services/enterprise");
vi.mock("@/services/reports");

vi.mock("@/context/filter-context", () => {
  const filters = {
    startDate: "",
    endDate: "",
    cityId: "",
    category: "",
    orderStatus: "completed",
  };
  const value = {
    filters,
    search: "",
    hasActiveFilters: false,
    setFilter: () => {},
    setSearch: () => {},
    clearFilters: () => {},
  };
  return { useFilters: () => value };
});

vi.mock("recharts", () => {
  const Box = ({ children }: { children?: unknown }) => <div>{children as any}</div>;
  return {
    ResponsiveContainer: Box,
    BarChart: Box,
    LineChart: Box,
    Bar: () => null,
    Line: () => null,
    XAxis: () => null,
    YAxis: () => null,
    CartesianGrid: () => null,
    Tooltip: () => null,
    Legend: () => null,
  };
});

const commandFixture = {
  health_score: {
    value: 62.19,
    label: "Moderate",
    method: "Equal average of available component scores.",
    components: [
      {
        key: "revenue_growth",
        label: "Revenue growth",
        score: 57.03,
        status: "available",
        note: "50 = flat growth; higher is better.",
      },
      {
        key: "profitability",
        label: "Profitability",
        score: null,
        status: "unavailable",
        note: "Gross margin unavailable.",
      },
    ],
  },
  revenue_growth_profitability: {
    revenue: 836524.4,
    revenue_growth_pct: 7.03,
    gross_profit: 466287.4,
    gross_margin_pct: 55.74,
    contribution_profit: 389906.94,
    net_profit: null,
    expense_data_status: "unavailable",
    comparison_basis: "window_halves",
  },
  customer_acquisition_retention: {
    new_customers: 122,
    active_customers: 465,
    retention_rate_pct: 73.33,
    repeat_purchase_rate_pct: 79.57,
    at_risk_customers: null,
  },
  sales_performance: {
    orders: 1361,
    orders_growth_pct: 106.53,
    avg_order_value: 614.64,
    aov_growth_pct: 0.25,
    highest_revenue_product: { name: "Mega Beef Burger" },
  },
  financial_risk_indicators: [
    {
      indicator: "Gross margin",
      value: 55.74,
      unit: "%",
      status: "healthy",
      basis: "Gross profit divided by net revenue.",
    },
  ],
  operational_efficiency: {
    contribution_margin_pct: 46.61,
    delivery_cost_share_of_revenue_pct: 9.13,
    discounted_order_share_pct: 45.04,
    orders_per_active_city: 136.1,
  },
  business_growth_opportunities: [
    {
      id: "opp-1",
      title: "Expand in Hyderabad",
      priority: "High",
      supporting_data: "Revenue 112518.5 and margin 56.31%.",
      business_impact: "High revenue potential.",
      recommended_action: "Run a targeted campaign.",
    },
  ],
  executive_summary: {
    risks: ["Operating expense records do not overlap the selected period."],
    recommended_actions: ["Review the weakest campaign ROI."],
  },
  alerts_summary: { count: 1 },
};

const forecastsFixture = {
  horizon_days: 30,
  revenue_forecast: {
    model: "ses",
    data_limitations: ["Revenue forecast uses daily totals."],
  },
  sales_forecast: {
    forecast_total: 101411.1,
    historical_total: 101640.1,
    historical_days: 30,
    output_type: "trained_model",
    model: "ses",
    metrics: { mae: 1414.05, mape: 60.01 },
    actual_vs_predicted: [{ date: "2026-11-23", actual: 2010, predicted: 4150.95 }],
    forecasts: [
      { date: "2026-12-23", predicted_revenue: 3380.37, lower_bound: 0, upper_bound: 8808.71 },
    ],
    data_limitations: ["Backtest window is short."],
  },
  profitability_forecast: {
    status: "ready",
    model: "ses",
    note: "Gross profit forecast uses monthly revenue minus COGS.",
    forecast: [{ month: "2027-01", value: 36500.2, lower_bound: 13871.44, upper_bound: 59128.97 }],
  },
  expense_trend_prediction: {
    status: "ready",
    note: "Expense trend uses all recorded months.",
    forecast: [{ month: "2025-01", value: 179288.35, lower_bound: 167219.48, upper_bound: 191357.22 }],
  },
  churn_prediction: { status: "ready", model: "churn_logistic_regression", predictions: [] },
  demand_forecast: { status: "baseline", model: "trailing_average", predictions: [] },
};

const alertConfigFixture = {
  thresholds: { revenue_drop_pct: 10, expense_increase_pct: 25 },
  notifications: {
    in_app: true,
    email: false,
    minimum_severity: "info",
    email_recipients: "",
  },
};

const alertsFixture = {
  count: 1,
  alerts: [
    {
      id: "alert-1",
      severity: "warning",
      type: "revenue_drop",
      affected_entity: "Company",
      current_value: 70000,
      baseline_value: 90000,
      threshold: "-10%",
      suggested_action: "Review declining cities.",
    },
  ],
  unavailable: [{ type: "inventory_shortage", label: "Inventory shortages", reason: "Not tracked." }],
  config: alertConfigFixture,
  thresholds: alertConfigFixture.thresholds,
};

const simulationFixture = {
  label: "Simulation only — estimates, not actual results.",
  baseline: { revenue: 836524.4, net_profit: null, marketing_spend: 42000 },
  simulated: { revenue: 995171.25, net_profit: -288248.29, marketing_spend: 50000 },
  change: { revenue: 158646.85, revenue_pct: 18.96 },
  baseline_sources: {
    marketing_spend: "historical data",
    operating_expenses: "unavailable",
    customer_acquisition_budget: "unavailable",
  },
  data_availability: { expense_data_available: false },
};

const periodComparisonFixture = {
  kind: "period",
  comparison: {
    month_comparison: {
      current_period: { start: "2026-01-01", end: "2026-01-31" },
      previous_period: { start: "2025-12-01", end: "2025-12-31" },
      metrics: {
        revenue: {
          current: 100,
          previous: 80,
          absolute_change: 20,
          percentage_change: 25,
          trend: "higher",
        },
      },
    },
  },
};

const productComparisonFixture = {
  kind: "product",
  options: {
    products: [
      { id: "PROD-005", name: "Mega Beef Burger" },
      { id: "PROD-011", name: "Farmhouse Pizza" },
    ],
  },
  selection: { left: "PROD-005", right: "PROD-011" },
  comparison: {
    entity_type: "product",
    left: { name: "Mega Beef Burger", raw: { product_id: "PROD-005" } },
    right: { name: "Farmhouse Pizza", raw: { product_id: "PROD-011" } },
    metrics: {
      revenue: {
        left: 32300,
        right: 28800,
        absolute_change: 3500,
        percentage_change: 12.15,
        trend: "higher",
      },
    },
  },
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchCommandCenter).mockResolvedValue(commandFixture);
  vi.mocked(fetchEnterpriseDecisions).mockResolvedValue({
    count: 0,
    recommendations: [],
    profitable_products: [],
    underperforming_locations: [],
  });
  vi.mocked(fetchEnterpriseForecasts).mockResolvedValue(forecastsFixture);
  vi.mocked(fetchEnterpriseAlerts).mockResolvedValue(alertsFixture);
  vi.mocked(fetchEnterpriseAlertConfig).mockResolvedValue(alertConfigFixture);
  vi.mocked(saveEnterpriseAlertConfig).mockResolvedValue({
    saved: true,
    config: {
      ...alertConfigFixture,
      thresholds: { ...alertConfigFixture.thresholds, revenue_drop_pct: 15 },
    },
  });
  vi.mocked(runEnterpriseSimulation).mockResolvedValue(simulationFixture);
  vi.mocked(fetchEnterpriseComparisons).mockImplementation(async (params) => {
    if (params.kind === "product") return productComparisonFixture;
    return periodComparisonFixture;
  });
  vi.mocked(downloadEnterpriseComparisonCsv).mockResolvedValue(new Blob(["csv"]));
  vi.mocked(generateReport).mockResolvedValue({
    success: true,
    data: {
      report_id: "r1",
      report_name: "Executive Business Report",
      report_type: "executive",
      format: "pdf",
      filename: "venturex-executive.pdf",
      file_size_bytes: 100,
      generated_at: "2026-12-22T00:00:00Z",
      message: "Report generated successfully.",
    },
    filters: {},
    meta: {},
  });
  vi.mocked(downloadReportFile).mockResolvedValue(undefined);
});

describe("EnterpriseIntelligencePage integration", () => {
  it("renders command center data from the backend, including growth opportunity fields", async () => {
    render(<EnterpriseIntelligencePage />);

    expect(await screen.findByText("Business health score")).toBeTruthy();
    expect(screen.getByText("62.19")).toBeTruthy();
    expect(screen.getAllByText(/Moderate/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Evidence: Revenue 112518.5 and margin 56.31%./)).toBeTruthy();
    expect(screen.getByText(/Impact: High revenue potential./)).toBeTruthy();
    expect(screen.getByText(/Action: Run a targeted campaign./)).toBeTruthy();
    expect(screen.getByText("Operating expense records do not overlap the selected period.")).toBeTruthy();
    expect(screen.getByText("Gross margin unavailable.")).toBeTruthy();
    expect(screen.getByText(/Review the weakest campaign ROI\./)).toBeTruthy();
    expect(fetchEnterpriseDecisions).not.toHaveBeenCalled();
  });

  it("loads forecasts with horizon changes, limitations and daily rows", async () => {
    render(<EnterpriseIntelligencePage />);
    fireEvent.click(screen.getByRole("button", { name: "Forecasts" }));

    expect(await screen.findByText("Predicted revenue (30 days)")).toBeTruthy();
    expect(fetchEnterpriseForecasts).toHaveBeenCalledWith(30, expect.any(AbortSignal));
    expect(screen.getByText("Forecast limitations")).toBeTruthy();
    expect(screen.getByText("Backtest window is short.")).toBeTruthy();
    expect(screen.getByText("Daily revenue forecast (estimates)")).toBeTruthy();
    expect(screen.getByText("2026-12-23")).toBeTruthy();
    expect(screen.getByText("Profitability forecast")).toBeTruthy();
    expect(screen.getByText("Expense trend prediction")).toBeTruthy();

    fireEvent.change(screen.getAllByRole("combobox")[0], { target: { value: "90" } });
    await waitFor(() => {
      expect(fetchEnterpriseForecasts).toHaveBeenCalledWith(90, expect.any(AbortSignal));
    });
  });

  it("saves valid alert settings and shows backend validation errors", async () => {
    render(<EnterpriseIntelligencePage />);
    fireEvent.click(screen.getByRole("button", { name: "Alerts" }));

    expect(await screen.findByText("Alert thresholds and notification preferences")).toBeTruthy();
    expect(screen.getAllByText("revenue drop pct").length).toBeGreaterThan(0);
    const thresholdInputs = screen.getAllByRole("spinbutton");
    fireEvent.change(thresholdInputs[0], { target: { value: "15" } });
    fireEvent.click(screen.getByRole("button", { name: "Save alert settings" }));

    await waitFor(() => {
      expect(saveEnterpriseAlertConfig).toHaveBeenCalledWith(
        expect.objectContaining({
          thresholds: expect.objectContaining({ revenue_drop_pct: 15 }),
          notifications: expect.objectContaining({ minimum_severity: "info" }),
        })
      );
    });
    expect(await screen.findByText("Alert settings saved.")).toBeTruthy();
  });

  it("keeps alert settings visible and shows the error when validation fails", async () => {
    vi.mocked(saveEnterpriseAlertConfig).mockRejectedValueOnce(
      new Error("Threshold 'revenue_drop_pct' must be between 0 and 100.")
    );
    render(<EnterpriseIntelligencePage />);
    fireEvent.click(screen.getByRole("button", { name: "Alerts" }));
    expect(await screen.findByText("Alert thresholds and notification preferences")).toBeTruthy();

    fireEvent.change(screen.getAllByRole("spinbutton")[0], { target: { value: "150" } });
    fireEvent.click(screen.getByRole("button", { name: "Save alert settings" }));

    expect(
      await screen.findByText("Threshold 'revenue_drop_pct' must be between 0 and 100.")
    ).toBeTruthy();
    expect(screen.getByText("Alert thresholds and notification preferences")).toBeTruthy();
    expect(screen.queryByText("Alert settings saved.")).toBeNull();
  });

  it("runs the what-if simulator with the entered inputs and renders the result", async () => {
    render(<EnterpriseIntelligencePage />);
    fireEvent.click(screen.getByRole("button", { name: "What-if simulator" }));

    fireEvent.change(screen.getByLabelText("Price change %"), { target: { value: "10" } });
    fireEvent.change(screen.getByLabelText("Sales volume change %"), { target: { value: "5" } });
    fireEvent.change(screen.getByLabelText("Marketing spend override"), {
      target: { value: "50000" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Run simulation" }));

    await waitFor(() => {
      expect(runEnterpriseSimulation).toHaveBeenCalledWith(
        expect.objectContaining({ order_status: "completed" }),
        expect.objectContaining({
          price_change_pct: 10,
          volume_change_pct: 5,
          marketing_spend_override: 50000,
          operating_expense_override: null,
          customer_acquisition_budget_override: null,
        })
      );
    });
    expect(await screen.findByText("995,171.25")).toBeTruthy();
    expect(screen.getByText(/Marketing source: historical data/)).toBeTruthy();
  });

  it("syncs product comparison selection with the backend selection", async () => {
    render(<EnterpriseIntelligencePage />);
    fireEvent.click(screen.getByRole("button", { name: "Comparisons" }));

    expect(await screen.findByText("Month comparison")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Comparison type"), { target: { value: "product" } });

    expect(await screen.findByText(/Mega Beef Burger vs Farmhouse Pizza/)).toBeTruthy();
    await waitFor(() => {
      expect(fetchEnterpriseComparisons).toHaveBeenCalledWith(
        expect.objectContaining({
          kind: "product",
          left: "PROD-005",
          right: "PROD-011",
        }),
        expect.any(AbortSignal)
      );
    });
    expect((screen.getByLabelText("Left product") as HTMLSelectElement).value).toBe("PROD-005");
    expect((screen.getByLabelText("Right product") as HTMLSelectElement).value).toBe("PROD-011");
  });

  it("generates and downloads an executive report in the chosen format", async () => {
    render(<EnterpriseIntelligencePage />);
    fireEvent.click(screen.getByRole("button", { name: "Executive report" }));

    expect(await screen.findByText("Executive report generator")).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Format"), { target: { value: "csv" } });
    fireEvent.click(screen.getByRole("button", { name: "Generate executive report" }));

    await waitFor(() => {
      expect(generateReport).toHaveBeenCalledWith(
        expect.objectContaining({
          report_type: "executive",
          format: "csv",
          order_status: "completed",
        })
      );
    });
    expect(await screen.findByText(/venturex-executive\.pdf/)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Download report" }));
    await waitFor(() => {
      expect(downloadReportFile).toHaveBeenCalledWith("r1", "venturex-executive.pdf");
    });
  });

  it("shows the error state and retries the failed request", async () => {
    vi.mocked(fetchCommandCenter).mockRejectedValue(new Error("API unavailable"));
    render(<EnterpriseIntelligencePage />);

    expect(await screen.findByText("API unavailable")).toBeTruthy();
    expect(fetchCommandCenter).toHaveBeenCalledTimes(1);
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => {
      expect(fetchCommandCenter).toHaveBeenCalledTimes(2);
    });
  });
});
