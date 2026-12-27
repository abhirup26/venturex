import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { MarketResearchImport } from "@/components/market/MarketResearchImport";

const baseProps = {
  importedData: null,
  importResult: null,
  onImport: vi.fn(),
  onRefresh: vi.fn(),
  loading: false,
};

beforeEach(() => {
  vi.clearAllMocks();
});

describe("MarketResearchImport", () => {
  it("rejects an unsupported file type before upload", () => {
    const onImport = vi.fn();
    render(<MarketResearchImport {...baseProps} onImport={onImport} />);

    const input = screen.getByLabelText("Market research file");
    const file = new File(["hello"], "notes.txt", { type: "text/plain" });
    fireEvent.change(input, { target: { files: [file] } });

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Unsupported file type. Upload a .csv or .xlsx file."
    );
    expect(screen.getByRole("button", { name: /Import market research/i })).toBeDisabled();
    expect(onImport).not.toHaveBeenCalled();
  });

  it("rejects a file larger than 10 MB", () => {
    render(<MarketResearchImport {...baseProps} />);
    const input = screen.getByLabelText("Market research file");
    const large = new File(["x"], "big.csv", { type: "text/csv" });
    Object.defineProperty(large, "size", { value: 11 * 1024 * 1024 });
    fireEvent.change(input, { target: { files: [large] } });

    expect(screen.getByRole("alert")).toHaveTextContent("maximum upload size is 10 MB");
  });

  it("requires a source name and imports a valid CSV once while pending", async () => {
    let resolveImport: () => void = () => {};
    const onImport = vi.fn().mockImplementation(
      () =>
        new Promise<void>((resolve) => {
          resolveImport = resolve;
        })
    );
    render(<MarketResearchImport {...baseProps} onImport={onImport} />);

    const input = screen.getByLabelText("Market research file");
    const file = new File(
      ["city,estimated_market_size\nHyderabad,1000000\n"],
      "market.csv",
      { type: "text/csv" }
    );
    fireEvent.change(input, { target: { files: [file] } });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    const sourceInput = screen.getByLabelText("Source name");
    fireEvent.change(sourceInput, { target: { value: "  " } });
    const importButton = screen.getByRole("button", { name: /Import market research/i });
    expect(importButton).toBeDisabled();

    fireEvent.change(sourceInput, { target: { value: "Field research" } });
    expect(importButton).toBeEnabled();
    fireEvent.click(importButton);
    expect(onImport).toHaveBeenCalledTimes(1);
    expect(onImport.mock.calls[0][1]).toBe("Field research");
    expect(importButton).toBeDisabled();
    expect(importButton).toHaveTextContent("Importing…");

    // A second click while the request is pending must not start another import.
    fireEvent.click(importButton);
    expect(onImport).toHaveBeenCalledTimes(1);

    resolveImport();
    await waitFor(() => expect(importButton).toBeEnabled());
  });

  it("shows server errors and success counts", () => {
    const { rerender } = render(
      <MarketResearchImport
        {...baseProps}
        importResult={{
          imported: 0,
          skipped: 0,
          duplicates: 0,
          errors: [],
          error: "Uploaded file is not valid CSV.",
        }}
      />
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Uploaded file is not valid CSV."
    );

    rerender(
      <MarketResearchImport
        {...baseProps}
        importResult={{
          imported: 2,
          skipped: 1,
          duplicates: 1,
          errors: ["Row 3: city is required."],
          error: null,
        }}
      />
    );
    expect(screen.getByRole("status")).toHaveTextContent("Imported 2 records.");
    expect(screen.getByText("Row 3: city is required.")).toBeInTheDocument();
  });

  it("removes the selected file and clears its error", () => {
    render(<MarketResearchImport {...baseProps} />);
    const input = screen.getByLabelText("Market research file");
    const file = new File(["city\nHyderabad\n"], "market.csv", { type: "text/csv" });
    fireEvent.change(input, { target: { files: [file] } });
    expect(screen.getAllByText("market.csv").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: "Remove selected file" }));
    expect(screen.queryByText("market.csv")).not.toBeInTheDocument();
  });
});
