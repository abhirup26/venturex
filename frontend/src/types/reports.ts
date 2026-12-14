// Types for the Reports & Export module (Part 11)

export interface ReportTemplate {
  report_type: string;
  title: string;
  description: string;
  sections: string[];
  default_format: string;
}

export interface ReportHistoryEntry {
  report_id: string;
  report_name: string;
  report_type: string;
  export_format: string;
  generated_at: string;
  applied_filters: Record<string, unknown>;
  file_status: string;
  file_size_bytes?: number;
}

export interface ReportHistoryResponse {
  reports: ReportHistoryEntry[];
  total: number;
}

export interface ReportKpi {
  label: string;
  value: number | null;
  format: string;
  note: string;
}

export interface ReportSection {
  title: string;
  content: string;
  rows: Record<string, unknown>[];
  note: string;
}

export interface ReportPreview {
  report_type: string;
  report_title: string;
  format: string;
  generated_at: string;
  filters: Record<string, unknown>;
  executive_summary: string;
  kpis: ReportKpi[];
  sections: ReportSection[];
  insights: unknown[];
  warnings: string[];
  data_source: string;
  note: string;
}

export interface ReportGenerateRequest {
  report_type: string;
  format: string;
  start_date?: string;
  end_date?: string;
  city_id?: number;
  category?: string;
  order_status?: string;
  segment?: string;
  include_charts?: boolean;
}

export interface ReportGenerateResponse {
  report_id: string;
  report_name: string;
  report_type: string;
  format: string;
  filename: string;
  file_size_bytes: number;
  generated_at: string;
  message: string;
}

export interface ApiReportPreviewResponse {
  success: boolean;
  data: ReportPreview;
  filters: Record<string, unknown>;
  meta: Record<string, unknown>;
}

export interface ApiReportGenerateResponse {
  success: boolean;
  data: ReportGenerateResponse;
  filters: Record<string, unknown>;
  meta: Record<string, unknown>;
}

export interface ApiReportHistoryResponse {
  success: boolean;
  data: ReportHistoryResponse;
  meta: Record<string, unknown>;
}

export interface ExportDataRequest {
  export_type: string;
  format: string;
  start_date?: string;
  end_date?: string;
  city_id?: number;
  category?: string;
  order_status?: string;
  segment?: string;
}

export type ReportFormat = 'pdf' | 'xlsx' | 'csv' | 'json';
export type ReportType = 'executive' | 'revenue' | 'customer' | 'product' | 'marketing' | 'financial' | 'market_expansion' | 'recommendations';
