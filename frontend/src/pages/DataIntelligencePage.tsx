import { useCallback, useEffect, useMemo, useState } from "react";
import { Database, Upload } from "lucide-react";

import { EmptyPanel, ErrorPanel } from "@/components/common/States";
import {
  createDataset,
  getCatalogue,
  listDatasets,
  uploadDatasetFile,
  type DatasetCatalogue,
  type DatasetSummary,
  type UploadReport,
} from "@/services/datasets";

function isUploadReport(value: UploadReport | { status: string }): value is UploadReport {
  return value.status === "ingested" && "quality" in value && "rows" in value;
}
import { errorMessage } from "@/services/api";

export default function DataIntelligencePage() {
  const [catalogue, setCatalogue] = useState<DatasetCatalogue | null>(null);
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [name, setName] = useState("");
  const [category, setCategory] = useState("sales");
  const [dataType, setDataType] = useState("orders");
  const [files, setFiles] = useState<Record<number, File | null>>({});
  const [reports, setReports] = useState<Record<number, UploadReport>>({});

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [cat, list] = await Promise.all([getCatalogue(), listDatasets()]);
      setCatalogue(cat);
      setDatasets(list.datasets);
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const categoryDatasets = useMemo(() => {
    if (!catalogue) return [];
    return Object.entries(catalogue.datasets)
      .filter(([, option]) => option.category === category)
      .map(([key]) => key);
  }, [catalogue, category]);

  useEffect(() => {
    if (categoryDatasets.length > 0 && !categoryDatasets.includes(dataType)) {
      setDataType(categoryDatasets[0]);
    }
  }, [categoryDatasets, dataType]);

  async function handleCreate(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim() || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const created = await createDataset({
        name: name.trim(),
        category,
        data_type: dataType,
      });
      setNotice(`Dataset "${created.name}" created. Upload a file to import it.`);
      setName("");
      await load();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  async function handleUpload(item: DatasetSummary) {
    const file = files[item.id];
    if (!file || busy) return;
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const report = await uploadDatasetFile(item.id, file);
      if (!isUploadReport(report)) {
        setError(report.message || "The file could not be imported.");
        setReports((current) => {
          const next = { ...current };
          delete next[item.id];
          return next;
        });
        await load();
        return;
      }
      setReports((current) => ({ ...current, [item.id]: report }));
      setNotice(
        `Upload finished for "${item.name}": ${report.inserted} row(s) written, ` +
          `${report.rows.rows_invalid} invalid, ${report.rows.rows_duplicate} duplicate.`
      );
      await load();
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  if (loading && !catalogue) {
    return <div className="p-6 text-sm text-slate-500">Loading data catalogue…</div>;
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-ink-900">
          Data Intelligence
        </h2>
        <p className="mt-1 text-sm text-slate-500">
          Register a dataset, upload a CSV or XLSX file, and review the quality
          report. Invalid rows are reported, never dropped silently.
        </p>
      </div>

      {error && <ErrorPanel message={error} />}
      {notice && (
        <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      )}

      <form
        onSubmit={handleCreate}
        className="rounded-xl border border-line bg-white p-4 shadow-sm dark:bg-slate-900"
      >
        <h3 className="text-sm font-semibold text-ink-900">Create a dataset</h3>
        <div className="mt-3 grid gap-3 sm:grid-cols-4">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            placeholder="Dataset name"
            aria-label="Dataset name"
            className="rounded-md border border-line px-3 py-2 text-sm"
          />
          <select
            value={category}
            onChange={(event) => setCategory(event.target.value)}
            aria-label="Category"
            className="rounded-md border border-line px-3 py-2 text-sm"
          >
            {(catalogue?.categories ?? []).map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
          <select
            value={dataType}
            onChange={(event) => setDataType(event.target.value)}
            aria-label="Dataset type"
            className="rounded-md border border-line px-3 py-2 text-sm"
          >
            {categoryDatasets.map((key) => (
              <option key={key} value={key}>
                {key}
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={busy || !name.trim()}
            className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50"
          >
            Create dataset
          </button>
        </div>
        {catalogue && (
          <p className="mt-2 text-xs text-slate-500">
            Accepted formats: {catalogue.formats.join(", ")}. Maximum size:{" "}
            {Math.round(catalogue.max_file_bytes / (1024 * 1024))} MB.
          </p>
        )}
      </form>

      {datasets.length === 0 ? (
        <EmptyPanel
          icon={<Database size={18} />}
          message="No datasets yet. Create a dataset above, then upload a file into it."
        />
      ) : (
        <div className="space-y-4">
          {datasets.map((item) => {
            const report = reports[item.id];
            const option = catalogue?.datasets[item.data_type];
            return (
              <div
                key={item.id}
                className="rounded-xl border border-line bg-white p-4 shadow-sm dark:bg-slate-900"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Database size={16} className="text-blue-600" />
                    <span className="font-medium text-ink-900">{item.name}</span>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                      {item.category} / {item.data_type}
                    </span>
                    <span className="text-xs text-slate-500">{item.status}</span>
                  </div>
                  <div className="text-xs text-slate-500">
                    {item.version_count} version(s)
                    {item.latest_quality?.score != null &&
                      ` · quality ${item.latest_quality.score}/100`}
                  </div>
                </div>

                {option && (
                  <p className="mt-1 text-xs text-slate-500">
                    Required columns: {option.required_columns.join(", ")}
                  </p>
                )}

                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <input
                    type="file"
                    aria-label={`Upload file for ${item.name}`}
                    accept={catalogue?.formats.join(",") ?? ".csv,.tsv,.xlsx"}
                    onChange={(event) => {
                      const file = event.target.files?.[0] ?? null;
                      setFiles((current) => ({ ...current, [item.id]: file }));
                    }}
                    className="text-sm"
                  />
                  <button
                    type="button"
                    disabled={busy || !files[item.id]}
                    onClick={() => void handleUpload(item)}
                    className="inline-flex items-center gap-1 rounded-md bg-blue-600 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
                  >
                    <Upload size={14} /> Upload
                  </button>
                </div>

                {report && (
                  <div className="mt-3 rounded-lg border border-line bg-slate-50 p-3 text-sm">
                    <div className="flex flex-wrap gap-4">
                      <span>
                        Quality: <strong>{report.quality?.score ?? "—"}</strong>{" "}
                        {report.quality?.grade ? `(grade ${report.quality.grade})` : ""}
                      </span>
                      <span>Rows read: {report.rows.rows_read}</span>
                      <span>Valid: {report.rows.rows_valid}</span>
                      <span>Invalid: {report.rows.rows_invalid}</span>
                      <span>Duplicate: {report.rows.rows_duplicate}</span>
                      <span>Inserted: {report.inserted}</span>
                      <span>Skipped: {report.skipped}</span>
                    </div>
                    {report.rows.rejected.length > 0 && (
                      <div className="mt-2">
                        <p className="font-medium text-ink-900">Reported rows</p>
                        <ul className="mt-1 space-y-1 text-xs text-slate-600">
                          {report.rows.rejected.slice(0, 20).map((entry, index) => (
                            <li key={index}>
                              {entry.row != null ? `Row ${entry.row}: ` : ""}
                              {entry.message}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
