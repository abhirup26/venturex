import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RecommendationsPage } from "@/pages/RecommendationsPage";
import { useRecommendations } from "@/hooks/useRecommendations";

vi.mock("@/hooks/useRecommendations");
vi.mock("react-router-dom", () => ({
  useSearchParams: () => [new URLSearchParams(window.location.search), () => {}],
}));
vi.mock("@/context/filter-context", () => {
  const filters = {
    startDate: "",
    endDate: "",
    cityId: "",
    category: "",
    orderStatus: "completed",
  };
  return {
    useFilters: () => ({
      filters,
      search: "",
      hasActiveFilters: false,
      setFilter: () => {},
      setSearch: () => {},
      clearFilters: () => {},
    }),
  };
});
const auth = { canWrite: true };
vi.mock("@/context/auth-context", () => ({ useAuth: () => auth }));

const recommendation = {
  id: "rec-1",
  category: "Revenue",
  title: "Improve average order value",
  description: "Bundle high-margin items with popular products.",
  priority: "High",
  status: "Not Started",
  overall_score: 82.5,
  rule_count: 3,
  confidence_label: "High",
  currency_code: "INR",
  impact_label: "High",
  urgency_label: "High",
  estimated_revenue_improvement: 100000,
  estimated_cost_reduction: 20000,
  data_completeness_score: 95,
  owner: null,
  target_completion_date: null,
  notes: [],
};

function makeHook(overrides: Record<string, unknown> = {}) {
  return {
    data: { recommendations: [recommendation] },
    summary: {
      total_recommendations: 1,
      high_and_critical_priority: 1,
      estimated_revenue_impact: 100000,
      estimated_cost_reduction: 20000,
      average_priority_score: 82.5,
      average_data_completeness: 95,
    },
    insights: [],
    priorityAnalysis: [],
    impactAnalysis: [],
    loading: false,
    error: null,
    refresh: vi.fn(),
    generate: vi.fn(),
    updateStatus: vi.fn().mockResolvedValue(true),
    assign: vi.fn().mockResolvedValue(true),
    addNote: vi.fn().mockResolvedValue(true),
    ...overrides,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  auth.canWrite = true;
});

describe("RecommendationsPage mutation controls", () => {
  it("updates status, shows the pending state and prevents a duplicate request", async () => {
    let resolveStatus: (value: boolean) => void = () => {};
    const pending = new Promise<boolean>((resolve) => {
      resolveStatus = resolve;
    });
    const updateStatus = vi.fn().mockReturnValue(pending);
    vi.mocked(useRecommendations).mockReturnValue(
      makeHook({ updateStatus }) as any
    );

    render(<RecommendationsPage />);
    const statusButton = screen.getByRole("button", { name: "Status for rec-1" });
    fireEvent.click(statusButton);
    fireEvent.click(screen.getByRole("button", { name: "In Progress" }));

    expect(updateStatus).toHaveBeenCalledWith("rec-1", "In Progress");
    expect(statusButton).toBeDisabled();
    expect(statusButton).toHaveTextContent("Saving…");

    resolveStatus(true);
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Status updated for rec-1."
    );
    await waitFor(() => expect(statusButton).toBeEnabled());
  });

  it("saves an owner assignment and shows the notice", async () => {
    const assign = vi.fn().mockResolvedValue(true);
    vi.mocked(useRecommendations).mockReturnValue(makeHook({ assign }) as any);

    render(<RecommendationsPage />);
    fireEvent.change(screen.getByLabelText("Owner for rec-1"), {
      target: { value: "  Asha Rao " },
    });
    const assignButton = screen.getByRole("button", { name: "Assign rec-1" });
    expect(assignButton).toBeEnabled();
    fireEvent.click(assignButton);

    await waitFor(() =>
      expect(assign).toHaveBeenCalledWith("rec-1", "Asha Rao", undefined)
    );
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Assignment saved for rec-1."
    );
  });

  it("adds a note, clears the input on success and keeps it on failure", async () => {
    const addNote = vi.fn().mockResolvedValueOnce(false).mockResolvedValueOnce(true);
    vi.mocked(useRecommendations).mockReturnValue(makeHook({ addNote }) as any);

    render(<RecommendationsPage />);
    fireEvent.change(screen.getByLabelText("Note author for rec-1"), {
      target: { value: "Ravi" },
    });
    const noteInput = screen.getByLabelText("Note for rec-1");
    fireEvent.change(noteInput, { target: { value: "First attempt" } });
    fireEvent.click(screen.getByRole("button", { name: "Add note for rec-1" }));
    await waitFor(() =>
      expect(addNote).toHaveBeenCalledWith("rec-1", "Ravi", "First attempt")
    );
    expect(noteInput).toHaveValue("First attempt");

    fireEvent.change(noteInput, { target: { value: "Second attempt" } });
    fireEvent.click(screen.getByRole("button", { name: "Add note for rec-1" }));
    await waitFor(() => expect(noteInput).toHaveValue(""));
    expect(await screen.findByRole("status")).toHaveTextContent(
      "Note added for rec-1."
    );
  });

  it("disables all mutation controls for a read-only role", () => {
    auth.canWrite = false;
    vi.mocked(useRecommendations).mockReturnValue(makeHook() as any);

    render(<RecommendationsPage />);
    expect(
      screen.getByText(/can view recommendations but cannot change/i)
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Status for rec-1" })).toBeDisabled();
    expect(screen.getByLabelText("Owner for rec-1")).toBeDisabled();
    expect(screen.getByLabelText("Target date for rec-1")).toBeDisabled();
    expect(screen.getByLabelText("Note for rec-1")).toBeDisabled();
    expect(screen.getByRole("button", { name: "Add note for rec-1" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Assign rec-1" })).toBeDisabled();
  });

  it("shows API errors from the hook as an alert", () => {
    vi.mocked(useRecommendations).mockReturnValue(
      makeHook({ error: "Request failed. Try again." }) as any
    );
    render(<RecommendationsPage />);
    expect(screen.getByRole("alert")).toHaveTextContent("Request failed. Try again.");
  });

  it("shows the empty state when no recommendations match the filters", () => {
    vi.mocked(useRecommendations).mockReturnValue(
      makeHook({
        data: { recommendations: [] },
        summary: null,
        loading: false,
      }) as any
    );
    render(<RecommendationsPage />);
    expect(screen.getByText("No matching recommendations")).toBeInTheDocument();
  });
});
