import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  FileSpreadsheet,
  Download,
  Trash2,
  Clock,
  FileText,
  File,
  BarChart3,
  Users,
  Package,
  Tag,
  DollarSign,
  MapPin,
  Lightbulb,
  AlertCircle,
  CheckCircle2,
  Loader2,
  Eye,
} from 'lucide-react';

import { useReports } from '@/hooks/useReports';
import { ErrorPanel } from '@/components/common/States';
import { TableCard } from '@/components/common/DataTable';
import { PageHeader } from '@/components/common/PageHeader';
import { KpiCard } from '@/components/dashboard/KpiCard';
import type { ReportType, ReportFormat } from '@/types/reports';

type Kpi = {
  id: string;
  label: string;
  value: number | null;
  format: string;
  available: boolean;
  note: string;
  suffix: string;
};

const REPORT_TYPES: { type: ReportType; label: string; icon: typeof BarChart3; description: string }[] = [
  { type: 'executive', label: 'Executive Business Report', icon: BarChart3, description: 'Comprehensive business overview with all modules' },
  { type: 'revenue', label: 'Revenue Analytics', icon: DollarSign, description: 'Revenue, orders, AOV, growth analysis' },
  { type: 'customer', label: 'Customer Intelligence', icon: Users, description: 'Customers, RFM, CLV, retention analysis' },
  { type: 'product', label: 'Product Performance', icon: Package, description: 'Products, categories, profitability' },
  { type: 'marketing', label: 'Marketing Performance', icon: Tag, description: 'Campaigns, discounts, ROI analysis' },
  { type: 'financial', label: 'Financial Performance', icon: DollarSign, description: 'P&L, profitability, break-even' },
  { type: 'market_expansion', label: 'Market Expansion', icon: MapPin, description: 'City opportunities, competitive analysis' },
  { type: 'recommendations', label: 'Business Recommendations', icon: Lightbulb, description: 'Prioritized recommendations with scores' },
];

const FORMATS: { format: ReportFormat; label: string; icon: typeof File; extension: string }[] = [
  { format: 'pdf', label: 'PDF', icon: FileText, extension: 'pdf' },
  { format: 'xlsx', label: 'Excel', icon: FileSpreadsheet, extension: 'xlsx' },
  { format: 'csv', label: 'CSV', icon: File, extension: 'csv' },
  { format: 'json', label: 'JSON', icon: File, extension: 'json' },
];

export function ReportsPage() {
  const [searchParams] = useSearchParams();
  const tabParam = searchParams.get('tab');
  const initialTab: 'templates' | 'builder' | 'history' =
    tabParam === 'builder' || tabParam === 'history' || tabParam === 'templates'
      ? tabParam
      : 'templates';
  const {
    templates,
    preview,
    history,
    generatedReport,
    loading,
    error,
    loadHistory,
    fetchPreview,
    generate,
    downloadReport: handleDownload,
    deleteReport: handleDelete,
  } = useReports();

  const [activeTab, setActiveTab] = useState<'templates' | 'builder' | 'history'>(initialTab);
  const [selectedType, setSelectedType] = useState<ReportType>('executive');
  const [selectedFormat, setSelectedFormat] = useState<ReportFormat>('pdf');
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [cityFilter, setCityFilter] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [segmentFilter, setSegmentFilter] = useState('');
  const [historySearch, setHistorySearch] = useState(() => searchParams.get('search') ?? '');
  const [selectedSections, setSelectedSections] = useState<string[]>([]);

  useEffect(() => {
    if (preview) {
      setSelectedSections(preview.sections.map((section) => section.title));
    }
  }, [preview]);

  const toggleSection = (title: string) => {
    setSelectedSections((current) =>
      current.includes(title)
        ? current.filter((item) => item !== title)
        : [...current, title]
    );
  };

  const handlePreview = () => {
    fetchPreview(selectedType, selectedFormat, {
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      city_id: cityFilter ? parseInt(cityFilter) : undefined,
      category: categoryFilter || undefined,
      order_status: 'completed',
      segment: segmentFilter || undefined,
    });
  };

  const handleGenerate = () => {
    generate({
      report_type: selectedType,
      format: selectedFormat,
      start_date: startDate || undefined,
      end_date: endDate || undefined,
      city_id: cityFilter ? parseInt(cityFilter) : undefined,
      category: categoryFilter || undefined,
      order_status: 'completed',
      segment: segmentFilter || undefined,
    });
  };

  const handleBuilderPreview = () => {
    fetchPreview(selectedType, selectedFormat, {
      order_status: 'completed',
    });
  };

  const handleBuilderGenerate = () => {
    generate({
      report_type: selectedType,
      format: selectedFormat,
      order_status: 'completed',
      custom_sections: selectedSections,
    });
  };

  const selectedTemplate = useMemo(
    () => templates.find((t) => t.report_type === selectedType),
    [templates, selectedType]
  );

  const totalReports = history.length;
  const filteredHistory = useMemo(() => {
    const query = historySearch.trim().toLowerCase();
    if (!query) return history;
    return history.filter((report) =>
      [report.report_name, report.report_type, report.export_format, report.report_id]
        .filter((value): value is string => typeof value === 'string')
        .some((value) => value.toLowerCase().includes(query))
    );
  }, [history, historySearch]);
  const thisMonthReports = history.filter((r) => {
    const d = new Date(r.generated_at);
    const now = new Date();
    return d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear();
  }).length;
  const availableTemplates = templates.length;

  const makeKpi = (id: string, label: string, value: number, note: string): Kpi => ({
    id,
    label,
    value,
    format: 'number',
    available: true,
    note,
    suffix: '',
  });

  const generatedReportPanel = generatedReport ? (
    <div className="mt-6 rounded-lg border border-emerald-200 bg-emerald-50 p-4 dark:border-emerald-500/30 dark:bg-emerald-500/10">
      <div className="flex items-center gap-2">
        <CheckCircle2 size={16} className="text-emerald-600 dark:text-emerald-400" />
        <span className="text-sm font-medium text-ink-900 dark:text-ink-50">Report Generated</span>
      </div>
      <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">{generatedReport.message}</p>
      <div className="mt-3 flex flex-wrap items-center gap-3">
        <span className="text-xs text-slate-500 dark:text-slate-400">
          {generatedReport.filename} ({generatedReport.file_size_bytes} bytes)
        </span>
        <button type="button" onClick={() => handleDownload(generatedReport.report_id, generatedReport.filename)} className="btn-primary">
          <Download size={14} />
          Download
        </button>
      </div>
    </div>
  ) : null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Reports & Export"
        description="Generate professional business reports from VentureX analytics. Export to PDF, Excel, CSV, or JSON."
        period={null}
        loading={loading}
        errorCount={error ? 1 : 0}
        onRetry={loadHistory}
      />

      {/* Stats */}
      <div data-visual-mask="reports-kpis" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard kpi={makeKpi('total_reports', 'Total Reports Generated', totalReports, 'All time')} icon={FileSpreadsheet} hint="All time" />
        <KpiCard kpi={makeKpi('monthly_reports', 'Reports This Month', thisMonthReports, 'Current month')} icon={Clock} hint="Current month" />
        <KpiCard kpi={makeKpi('templates', 'Available Templates', availableTemplates, 'Report types')} icon={FileText} hint="Report types" />
        <KpiCard kpi={makeKpi('formats', 'Export Formats', 4, 'PDF, Excel, CSV, JSON')} icon={Download} hint="PDF, Excel, CSV, JSON" />
      </div>

      {error && <ErrorPanel message={error} onRetry={loadHistory} />}

      {/* Tabs */}
      <div className="flex gap-1 border-b border-line/70">
        {(['templates', 'builder', 'history'] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setActiveTab(tab)}
            className={[
              'px-4 py-2 text-sm font-medium border-b-2 transition-colors',
              activeTab === tab
                ? 'border-blue-500 text-ink-900'
                : 'border-transparent text-slate-500 hover:text-slate-700',
            ].join(' ')}
          >
            {tab === 'templates' ? 'Standard Templates' : tab === 'builder' ? 'Custom Builder' : 'Report History'}
          </button>
        ))}
      </div>

      {/* Templates Tab */}
      {activeTab === 'templates' && (
        <div className="card p-5">
          <div className="mb-4 flex flex-wrap items-start gap-4">
            <div className="flex-1">
              <label className="text-xs font-medium text-slate-500">Report Type</label>
              <div className="mt-1 flex flex-wrap gap-2">
                {REPORT_TYPES.map((rt) => (
                  <button
                    key={rt.type}
                    type="button"
                    onClick={() => setSelectedType(rt.type)}
                    className={[
                      'flex items-center gap-2 rounded-lg border px-3 py-2 text-sm transition-colors',
                      selectedType === rt.type ? 'border-blue-500 bg-blue-50 text-ink-900' : 'border-slate-200 bg-white text-slate-600',
                    ].join(' ')}
                  >
                    <rt.icon size={14} />
                    {rt.label}
                  </button>
                ))}
              </div>
            </div>
            <div className="w-full sm:w-auto">
              <label className="text-xs font-medium text-slate-500">Format</label>
              <div className="mt-1 flex flex-wrap gap-2">
                {FORMATS.map((fmt) => (
                  <button
                    key={fmt.format}
                    type="button"
                    onClick={() => setSelectedFormat(fmt.format)}
                    className={[
                      'flex items-center gap-1.5 whitespace-nowrap rounded-lg border px-3 py-2 text-sm transition-colors',
                      selectedFormat === fmt.format ? 'border-blue-500 bg-blue-50 text-ink-900' : 'border-slate-200 bg-white text-slate-600',
                    ].join(' ')}
                  >
                    <fmt.icon size={14} />
                    {fmt.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {selectedTemplate && (
            <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
              <h4 className="text-sm font-semibold text-ink-900">{selectedTemplate.title}</h4>
              <p className="text-xs text-slate-600">{selectedTemplate.description}</p>
              <div className="flex flex-wrap gap-1">
                {selectedTemplate.sections.map((s) => (
                  <span key={s} className="rounded-full bg-white border border-slate-200 px-2 py-0.5 text-xs text-slate-600">
                    {s.replace(/_/g, ' ')}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Filters */}
          <div className="flex flex-wrap items-end gap-4 pt-4 border-t border-line/70">
            <div className="w-[180px]">
              <label className="block text-xs font-medium text-slate-500 mb-1">Start Date</label>
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="input-field" />
            </div>
            <div className="w-[180px]">
              <label className="block text-xs font-medium text-slate-500 mb-1">End Date</label>
              <input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="input-field" />
            </div>
            <div className="w-[160px]">
              <label className="block text-xs font-medium text-slate-500 mb-1">City ID</label>
              <input type="number" value={cityFilter} onChange={(e) => setCityFilter(e.target.value)} placeholder="Optional" className="input-field" />
            </div>
            <div className="w-[160px]">
              <label className="block text-xs font-medium text-slate-500 mb-1">Category</label>
              <input type="text" value={categoryFilter} onChange={(e) => setCategoryFilter(e.target.value)} placeholder="Optional" className="input-field" />
            </div>
            <div className="w-[160px]">
              <label className="block text-xs font-medium text-slate-500 mb-1">Segment</label>
              <input type="text" value={segmentFilter} onChange={(e) => setSegmentFilter(e.target.value)} placeholder="Optional" className="input-field" />
            </div>
          </div>

          {/* Actions */}
          <div className="flex flex-wrap items-center gap-3 mt-5">
            <button type="button" onClick={handlePreview} disabled={loading} className="btn-ghost">
              {loading ? <Loader2 size={14} className="animate-spin" /> : <Eye size={14} />}
              Preview
            </button>
            <button type="button" onClick={handleGenerate} disabled={loading || !selectedTemplate} className="btn-primary">
              {loading && !generatedReport ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
              Generate Report
            </button>
          </div>

          {/* Preview */}
          {preview && (
            <div className="mt-6 space-y-4">
              <div className="flex items-center gap-2">
                <CheckCircle2 size={16} className="text-emerald-600" />
                <span className="text-sm font-medium text-ink-900">Preview Loaded</span>
              </div>

              {preview.executive_summary && (
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
                  <h5 className="text-sm font-semibold text-ink-900 mb-2">Executive Summary</h5>
                  <p className="text-sm text-slate-600">{preview.executive_summary}</p>
                </div>
              )}

              {preview.kpis.length > 0 && (
                <div className="space-y-3">
                  <h5 className="text-sm font-semibold text-ink-900">Key Performance Indicators</h5>
                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                    {preview.kpis.map((kpi, i) => (
                      <div key={i} className="kpi-card">
                        <div className="space-y-1.5">
                          <p className="text-xs font-medium text-slate-500 truncate">{kpi.label}</p>
                          <p className="text-lg font-semibold text-ink-900 tabular-nums">
                            {kpi.value !== null ? (
                              kpi.format === 'currency' ? `₹${kpi.value.toLocaleString()}` :
                              kpi.format === 'percent' ? `${kpi.value.toFixed(2)}%` :
                              kpi.value.toLocaleString()
                            ) : 'N/A'}
                          </p>
                          {kpi.note && <p className="text-xs text-slate-400">{kpi.note}</p>}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {preview.sections.length > 0 && (
                <div className="space-y-4">
                  <h5 className="text-sm font-semibold text-ink-900">Report Sections</h5>
                  {preview.sections.map((section, i) => (
                    <div key={i} className="card p-4">
                      <h6 className="text-sm font-semibold text-ink-900 mb-2">{section.title}</h6>
                      {section.content && <p className="text-xs text-slate-600 mb-3">{section.content}</p>}
                      {section.rows.length > 0 && (
                        <div className="overflow-x-auto">
                          <table className="w-full border-collapse text-xs">
                            <thead>
                              <tr className="border-b border-slate-200">
                                {Object.keys(section.rows[0]).map((key) => (
                                  <th key={key} className="px-2 py-1 text-left font-medium text-slate-500">
                                    {key.replace(/_/g, ' ')}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {section.rows.map((row, ri) => (
                                <tr key={ri} className="border-b border-slate-100">
                                  {Object.values(row).map((val, ci) => (
                                    <td key={ci} className="px-2 py-1 text-slate-700">
                                      {typeof val === 'number' ? val.toLocaleString() : String(val)}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                      {section.note && <p className="mt-2 text-2xs text-slate-400 italic">{section.note}</p>}
                    </div>
                  ))}
                </div>
              )}

              {preview.warnings.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
                  <div className="flex items-center gap-2 text-amber-800">
                    <AlertCircle size={14} />
                    <span className="text-xs font-medium">Notes</span>
                  </div>
                  {preview.warnings.map((w, i) => (
                    <p key={i} className="mt-1 text-xs text-amber-700">{w}</p>
                  ))}
                </div>
              )}
            </div>
          )}

          {generatedReportPanel}
        </div>
      )}

      {/* Builder Tab */}
      {activeTab === 'builder' && (
        <div className="card space-y-5 p-5">
          <div>
            <h3 className="section-title">Custom report builder</h3>
            <p className="section-subtitle">
              Choose a report type and format, load a preview, then select the sections to include in the report.
            </p>
          </div>

          <div className="flex flex-wrap items-end gap-4">
            <div className="w-[260px]">
              <label htmlFor="builder-report-type" className="mb-1 block text-xs font-medium text-slate-500 dark:text-slate-400">
                Report type
              </label>
              <select
                id="builder-report-type"
                value={selectedType}
                onChange={(event) => setSelectedType(event.target.value as ReportType)}
                className="select-field"
              >
                {REPORT_TYPES.map((rt) => (
                  <option key={rt.type} value={rt.type}>{rt.label}</option>
                ))}
              </select>
            </div>
            <div className="w-[160px]">
              <label htmlFor="builder-format" className="mb-1 block text-xs font-medium text-slate-500 dark:text-slate-400">
                Format
              </label>
              <select
                id="builder-format"
                value={selectedFormat}
                onChange={(event) => setSelectedFormat(event.target.value as ReportFormat)}
                className="select-field"
              >
                {FORMATS.map((fmt) => (
                  <option key={fmt.format} value={fmt.format}>{fmt.label}</option>
                ))}
              </select>
            </div>
            <button type="button" onClick={handleBuilderPreview} disabled={loading} className="btn-secondary">
              {loading ? <Loader2 size={14} className="animate-spin" /> : <Eye size={14} />}
              Preview
            </button>
          </div>

          {preview && preview.sections.length > 0 && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-sm font-semibold text-ink-900 dark:text-ink-50">Report sections</h4>
                <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400">
                  Sections ({selectedSections.length} of {preview.sections.length} selected)
                </span>
              </div>
              <div className="space-y-2">
                {preview.sections.map((section) => {
                  const checked = selectedSections.includes(section.title);
                  return (
                    <div key={section.title} className="rounded-lg border border-line bg-canvas/60 p-3 dark:bg-white/[0.03]">
                      <label className="flex items-start gap-2.5 text-sm font-medium text-ink-900 dark:text-ink-50">
                        <input
                          type="checkbox"
                          aria-label={section.title}
                          checked={checked}
                          onChange={() => toggleSection(section.title)}
                          className="mt-0.5 h-4 w-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500"
                        />
                        <span>{section.title}</span>
                      </label>
                      {section.content && (
                        <p className="mt-1 pl-6 text-xs text-slate-600 dark:text-slate-300">{section.content}</p>
                      )}
                    </div>
                  );
                })}
              </div>
              <button
                type="button"
                onClick={handleBuilderGenerate}
                disabled={loading || selectedSections.length === 0}
                className="btn-primary"
              >
                {loading && !generatedReport ? <Loader2 size={14} className="animate-spin" /> : <Download size={14} />}
                Generate Custom Report
              </button>
            </div>
          )}

          {generatedReportPanel}
        </div>
      )}

      {/* History Tab */}
      {activeTab === 'history' && (
        <TableCard
          title="Report History"
          subtitle={`${history.length} reports generated`}
          loading={loading}
          isEmpty={history.length === 0}
          emptyMessage="No reports generated yet."
        >
          {history.length > 0 && (
            <div className="space-y-3">
              <div className="flex flex-wrap items-center gap-3">
                <input
                  type="search"
                  value={historySearch}
                  onChange={(event) => setHistorySearch(event.target.value)}
                  placeholder="Report name, type or ID"
                  aria-label="Search report history"
                  className="input-field max-w-sm"
                />
                <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400">
                  {filteredHistory.length} of {history.length} reports match
                </span>
              </div>
              {filteredHistory.length === 0 ? (
                <p className="rounded-lg border border-dashed border-line bg-canvas/60 p-4 text-sm text-slate-500">
                  No reports match this search.
                </p>
              ) : (
              <div className="space-y-2">
              {filteredHistory.map((report) => (
                <div
                  key={report.report_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-white p-3"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-100 shrink-0">
                      <FileText size={14} className="text-slate-500" />
                    </span>
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-ink-900 truncate">{report.report_name}</p>
                      <p className="text-xs text-slate-500">
                        {report.report_type.replace(/_/g, ' ')} · {report.export_format.toUpperCase()}
                      </p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="text-xs text-slate-400 w-20 shrink-0">
                      {new Date(report.generated_at).toLocaleString()}
                    </span>
                    <span className={`text-xs px-2 py-0.5 rounded ${
                      report.file_status === 'available' ? 'bg-emerald-50 text-emerald-700' :
                      report.file_status === 'deleted' ? 'bg-red-50 text-red-700' :
                      'bg-amber-50 text-amber-700'
                    }`}>
                      {report.file_status}
                    </span>
                    {report.file_status === 'available' && (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleDownload(report.report_id, report.report_name.replace(/[^a-zA-Z0-9]/g, '_') + '.' + report.export_format)}
                          className="btn-ghost"
                          title="Download"
                        >
                          <Download size={13} />
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDelete(report.report_id)}
                          className="btn-ghost text-red-600 hover:bg-red-50"
                          title="Delete"
                        >
                          <Trash2 size={13} />
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              </div>
              )}
            </div>
          )}
        </TableCard>
      )}
    </div>
  );
}
