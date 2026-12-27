import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ReportsPage } from "@/pages/ReportsPage";
import {
  fetchReportPreview,
  fetchReportTemplates,
  generateReport,
  getReportHistory,
} from "@/services/reports";

vi.mock("@/services/reports");
vi.mock("react-router-dom", () => ({
  useSearchParams: () => [new URLSearchParams(window.location.search), () => {}],
}));
vi.mock("@/hooks/useCities", () => {
  const value = { cities: [], loading: false, error: null };
  return { useCities: () => value };
});
vi.mock("@/hooks/useCategories", () => {
  const value = { categories: [], loading: false, error: null };
  return { useCategories: () => value };
});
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

const templatesFixture = [
  {
    report_type: "executive",
    title: "Executive Business Report",
    description: "Comprehensive business overview.",
    sections: ["executive_summary", "revenue_performance"],
    default_format: "pdf",
  },
];

const previewFixture = {
  report_type: "executive",
  report_title: "Executive Business Report",
  format: "pdf",
  generated_at: "2026-12-22T00:00:00Z",
  filters: {},
  executive_summary: "Summary from database.",
  kpis: [],
  sections: [
    { title: "Revenue Performance", content: "Revenue content", rows: [], note: "" },
    { title: "Customer Growth", content: "Customer content", rows: [], note: "" },
  ],
  insights: [],
  warnings: [],
  data_source: "SYNTHETIC DEMO DATA",
  note: "",
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(fetchReportTemplates).mockResolvedValue(templatesFixture);
  vi.mocked(getReportHistory).mockResolvedValue({
    success: true,
    data: { reports: [], total: 0 },
    meta: {},
  });
  vi.mocked(fetchReportPreview).mockResolvedValue({
    success: true,
    data: previewFixture,
    filters: {},
    meta: {},
  });
  vi.mocked(generateReport).mockResolvedValue({
    success: true,
    data: {
      report_id: "r1",
      report_name: "Executive Business Report",
      report_type: "executive",
      format: "pdf",
      filename: "venturex-executive.pdf",
      file_size_bytes: 120,
      generated_at: "2026-12-22T00:00:00Z",
      message: "Report generated successfully.",
    },
    filters: {},
    meta: {},
  });
});

describe("ReportsPage integration", () => {
  it("builds a custom report from selected preview sections", async () => {
    window.history.replaceState({}, "", "/reports?tab=builder");
    render(<ReportsPage />);

    expect(await screen.findByText("Custom report builder")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Preview" }));

    expect(await screen.findByText("Sections (2 of 2 selected)")).toBeTruthy();
    expect(fetchReportPreview).toHaveBeenCalledWith(
      "executive",
      "pdf",
      expect.objectContaining({ order_status: "completed" }),
      expect.any(AbortSignal)
    );

    fireEvent.click(screen.getByLabelText("Customer Growth"));
    expect(screen.getByText("Sections (1 of 2 selected)")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Generate Custom Report" }));

    await waitFor(() => {
      expect(generateReport).toHaveBeenCalledWith(
        expect.objectContaining({
          report_type: "executive",
          format: "pdf",
          custom_sections: ["Revenue Performance"],
        }),
        expect.any(AbortSignal)
      );
    });
    expect(await screen.findByText("Report Generated")).toBeTruthy();
  });

  it("opens report history from a search link and filters it", async () => {
    vi.mocked(getReportHistory).mockResolvedValue({
      success: true,
      data: {
        reports: [
          {
            report_id: "r1",
            report_name: "Executive Business Report",
            report_type: "executive",
            export_format: "pdf",
            generated_at: "2026-12-22T00:00:00Z",
            applied_filters: {},
            file_status: "available",
            file_size_bytes: 120,
          },
        ],
        total: 1,
      },
      meta: {},
    });

    window.history.replaceState({}, "", "/reports?tab=history&search=Executive");
    render(<ReportsPage />);

    expect(await screen.findByText("Executive Business Report")).toBeTruthy();
    const filterInput = screen.getByPlaceholderText("Report name, type or ID") as HTMLInputElement;
    expect(filterInput.value).toBe("Executive");
    expect(screen.getByText(/1 of 1 reports match/)).toBeTruthy();

    fireEvent.change(filterInput, { target: { value: "missing" } });
    expect(await screen.findByText("No reports match this search.")).toBeTruthy();
  });
});
