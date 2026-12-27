import { useState, useCallback } from "react";
import { Upload, FileSpreadsheet, FileText, AlertCircle, CheckCircle, X, RefreshCw } from "lucide-react";
import type { ImportedDataData, MarketResearchRow, ImportedCompetitorRow } from "@/types/market";
import { formatINR, formatNumber, formatDate } from "@/utils/format";
import { ChartCard } from "@/components/charts/ChartCard";
import { DataTable, TableCard } from "@/components/common/DataTable";
import { EmptyPanel } from "@/components/common/States";

const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

interface MarketResearchImportProps {
  importedData: ImportedDataData | null;
  importResult: {
    imported: number;
    skipped: number;
    duplicates: number;
    errors?: string[];
    error: string | null;
  } | null;
  onImport: (file: File, sourceName: string) => void;
  onRefresh: () => void;
  loading: boolean;
}

export function MarketResearchImport({
  importedData,
  importResult,
  onImport,
  onRefresh,
  loading,
}: MarketResearchImportProps) {
  const [dragActive, setDragActive] = useState(false);
  const [file, setFile] = useState<File | null>(null);
  const [sourceName, setSourceName] = useState("USER_UPLOAD");
  const [importing, setImporting] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);

  const handleFile = useCallback((f: File) => {
    const name = f.name.toLowerCase();
    const allowed =
      name.endsWith(".csv") || name.endsWith(".xlsx") || name.endsWith(".xls");
    if (!allowed) {
      setFile(null);
      setValidationError("Unsupported file type. Upload a .csv or .xlsx file.");
      return;
    }
    if (f.size > MAX_UPLOAD_BYTES) {
      setFile(null);
      setValidationError("The file is too large. The maximum upload size is 10 MB.");
      return;
    }
    setValidationError(null);
    setFile(f);
    setDragActive(false);
  }, []);

  const handleDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragActive(false);
      const f = e.dataTransfer.files[0];
      if (f) handleFile(f);
    },
    [handleFile],
  );

  const handleImport = useCallback(async () => {
    const source = sourceName.trim();
    if (!file || !source || importing || validationError) return;
    setImporting(true);
    try {
      await onImport(file, source);
    } finally {
      setImporting(false);
    }
  }, [file, sourceName, onImport, importing, validationError]);

  const marketRows = importedData?.market_research ?? [];
  const compRows = importedData?.imported_competitors ?? [];

  const marketColumns = [
    {
      key: "source",
      header: "Source",
      align: "left" as const,
      render: (row: MarketResearchRow) => (
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          {row.source_name}
        </span>
      ),
    },
    {
      key: "city",
      header: "City",
      align: "left" as const,
      render: (row: MarketResearchRow) => (
        <span className="font-medium text-ink-900">{row.city ?? "—"}</span>
      ),
    },
    {
      key: "marketSize",
      header: "Market size",
      align: "right" as const,
      render: (row: MarketResearchRow) =>
        row.estimated_market_size !== null ? (
          <span className="tabular-nums">
            {formatINR(row.estimated_market_size, { compact: true })}
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "population",
      header: "Population",
      align: "right" as const,
      render: (row: MarketResearchRow) =>
        row.population !== null ? (
          <span className="tabular-nums">{formatNumber(row.population)}</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "compCount",
      header: "Competitor count",
      align: "right" as const,
      render: (row: MarketResearchRow) =>
        row.competitor_count !== null ? (
          <span className="tabular-nums">{formatNumber(row.competitor_count)}</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "demand",
      header: "Est. demand",
      align: "right" as const,
      render: (row: MarketResearchRow) =>
        row.estimated_demand !== null ? (
          <span className="tabular-nums">
            {formatINR(row.estimated_demand, { compact: true })}
          </span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "confidence",
      header: "Confidence",
      align: "left" as const,
      render: (row: MarketResearchRow) =>
        row.confidence_level ?? <span className="text-slate-400">—</span>,
    },
    {
      key: "date",
      header: "Research date",
      align: "left" as const,
      render: (row: MarketResearchRow) =>
        row.research_date ? formatDate(row.research_date) : <span className="text-slate-400">—</span>,
    },
  ];

  const compColumns = [
    {
      key: "source",
      header: "Source",
      align: "left" as const,
      render: (row: ImportedCompetitorRow) => (
        <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 dark:bg-emerald-500/10 dark:text-emerald-300">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
          {row.data_source}
        </span>
      ),
    },
    {
      key: "name",
      header: "Competitor",
      align: "left" as const,
      render: (row: ImportedCompetitorRow) => (
        <div className="flex flex-col">
          <span className="font-medium text-ink-900">{row.name}</span>
          <span className="text-2xs text-slate-400">{row.city ?? "—"}</span>
        </div>
      ),
    },
    {
      key: "pricing",
      header: "Pricing position",
      align: "left" as const,
      render: (row: ImportedCompetitorRow) =>
        row.pricing_position ?? <span className="text-slate-400">—</span>,
    },
    {
      key: "rating",
      header: "Rating",
      align: "right" as const,
      render: (row: ImportedCompetitorRow) =>
        row.customer_rating !== null ? (
          <span className="tabular-nums">{row.customer_rating.toFixed(1)}</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "marketShare",
      header: "Est. market share",
      align: "right" as const,
      render: (row: ImportedCompetitorRow) =>
        row.estimated_market_share !== null ? (
          <span className="tabular-nums">{row.estimated_market_share.toFixed(1)}%</span>
        ) : (
          <span className="text-slate-400">—</span>
        ),
    },
    {
      key: "date",
      header: "Last updated",
      align: "left" as const,
      render: (row: ImportedCompetitorRow) =>
        row.last_updated ? formatDate(row.last_updated) : <span className="text-slate-400">—</span>,
    },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <h3 className="section-title">Market research import</h3>
          <p className="section-subtitle">
            Upload external market research (CSV or Excel) to add verified market data. Imported
            records are labelled separately from synthetic demo data.
          </p>
        </div>
        {importedData && (
          <span className="chip" data-visual-mask="import-count">
            <FileSpreadsheet size={12} className="text-slate-400" />
            {marketRows.length} market · {compRows.length} competitor records
          </span>
        )}
      </div>

      {validationError && (
        <div role="alert" className="mt-2 rounded-lg border border-red-200 bg-red-50 p-2 text-xs text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300">
          {validationError}
        </div>
      )}
      {importResult?.error && (
        <div role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-700 dark:border-red-500/20 dark:bg-red-500/10 dark:text-red-300">
          <AlertCircle size={13} className="inline mr-1" />
          {importResult.error}
        </div>
      )}

      {importResult && !importResult.error && importResult.errors && importResult.errors.length > 0 && (
        <ul className="space-y-1 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-500/20 dark:bg-amber-500/10 dark:text-amber-300">
          {importResult.errors.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}

      {importResult && !importResult.error && importResult.imported > 0 && (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50/60 px-3 py-2 text-xs text-emerald-800 dark:border-emerald-500/20 dark:bg-emerald-500/10 dark:text-emerald-300">
          <CheckCircle size={13} className="inline mr-1" />
          Imported {importResult.imported} record
          {importResult.imported === 1 ? "" : "s"}.{" "}
          {importResult.skipped > 0 ? `Skipped ${importResult.skipped}.` : ""}
          {importResult.duplicates > 0 ? `Duplicates skipped: ${importResult.duplicates}.` : ""}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ChartCard
          title="Upload market research"
          subtitle="CSV or Excel with columns like: city, estimated_market_size, population, competitor_count, source_name, research_date, confidence_level"
        >
          <div className="space-y-4">
            <div
              className={[
                "relative border-2 border-dashed rounded-lg p-6 text-center transition-colors",
                dragActive
                  ? "border-blue-400 bg-blue-50/40 dark:bg-blue-500/10"
                  : "border-slate-300 bg-slate-50/40 dark:border-white/15 dark:bg-white/[0.03]",
              ].join(" ")}
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={handleDrop}
            >
              <Upload
                size={28}
                className={["mx-auto mb-2", dragActive ? "text-blue-600 dark:text-blue-400" : "text-slate-400"].join(" ")}
              />
              <p className="text-sm font-medium text-ink-900">
                {file ? file.name : "Drop a CSV or Excel file here"}
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                or click to browse
              </p>
              <input
                type="file"
                aria-label="Market research file"
                accept=".csv,.xlsx,.xls"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) handleFile(f);
                }}
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer"
              />
            </div>

            {file && (
              <div className="flex items-center gap-2">
                <FileText
                  size={16}
                  className="text-slate-400"
                  type={file.type.includes("excel") ? "file-excel" : "file-text"}
                />
                <span className="text-xs text-slate-600 dark:text-slate-300 truncate">{file.name}</span>
                <button
                  type="button"
                  aria-label="Remove selected file"
                  onClick={() => {
                    setFile(null);
                    setValidationError(null);
                  }}
                  className="ml-auto rounded-md p-1 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-white/5 dark:hover:text-slate-300"
                >
                  <X size={13} />
                </button>
              </div>
            )}

            <div className="flex flex-col gap-2">
              <div className="flex items-center justify-between">
                <label htmlFor="source-name" className="text-xs text-slate-600 dark:text-slate-300">
                  Source name
                </label>
                <span className="text-2xs text-slate-400">Tags imported records</span>
              </div>
              <input
                id="source-name"
                type="text"
                value={sourceName}
                onChange={(e) => setSourceName(e.target.value)}
                className="input-field"
                placeholder="USER_UPLOAD"
              />
            </div>

            <button
              type="button"
              onClick={handleImport}
              disabled={!file || importing || Boolean(validationError) || !sourceName.trim()}
              className="btn-primary w-full"
            >
              {importing ? (
                <>
                  <RefreshCw size={14} className="animate-spin mr-2" />
                  Importing…
                </>
              ) : (
                <>
                  <Upload size={14} className="mr-2" />
                  Import market research
                </>
              )}
            </button>
          </div>
        </ChartCard>

        <div className="space-y-4">
          <TableCard
            title="Imported market research"
            subtitle="User-imported market data. Labelled by source name."
            count={`${marketRows.length} records`}
            countMask
            loading={loading}
            isEmpty={!marketRows.length && !loading}
            emptyMessage="No imported market research on file."
            actions={
              <button
                type="button"
                onClick={onRefresh}
                disabled={loading}
                className="btn-ghost text-xs"
              >
                <RefreshCw size={12} className={loading ? "animate-spin" : ""} />
                Refresh
              </button>
            }
          >
            {marketRows.length === 0 && !loading ? (
              <EmptyPanel message="No imported market research." />
            ) : (
              <DataTable
                columns={marketColumns}
                rows={marketRows}
                rowKey={(row) => `market-${row.id}`}
                minWidth={560}
                maskRows
              />
            )}
          </TableCard>

          <TableCard
            title="Imported competitors"
            subtitle="User-imported competitor records. Labelled by source."
            count={`${compRows.length} records`}
            countMask
            loading={loading}
            isEmpty={!compRows.length && !loading}
            emptyMessage="No imported competitor data."
          >
            {compRows.length === 0 && !loading ? (
              <EmptyPanel message="No imported competitor data." />
            ) : (
              <DataTable
                columns={compColumns}
                rows={compRows}
                rowKey={(row) => `comp-${row.id}`}
                minWidth={480}
                maskRows
              />
            )}
          </TableCard>
        </div>
      </div>
    </div>
  );
}
