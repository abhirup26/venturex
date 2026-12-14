// API wrappers for the Reports & Export module (Part 11)

import { http } from './api';
import type {
  ApiReportGenerateResponse,
  ApiReportHistoryResponse,
  ReportFormat,
  ReportType,
} from '@/types/reports';
import type { ApiParams } from '@/types/api';

export async function fetchReportTemplates(): Promise<any[]> {
  const response = await http.get('/reports/templates');
  return response.data.data.templates;
}

export async function fetchReportPreview(
  reportType: ReportType,
  format: ReportFormat,
  params?: ApiParams,
  signal?: AbortSignal
): Promise<any> {
  const response = await http.post(
    '/reports/preview',
    { report_type: reportType, format },
    { params, signal, headers: { 'Content-Type': 'application/json' } }
  );
  return response.data;
}

export async function generateReport(
  request: any,
  signal?: AbortSignal
): Promise<ApiReportGenerateResponse> {
  const response = await http.post(
    '/reports/generate',
    request,
    { signal, headers: { 'Content-Type': 'application/json' } }
  );
  return response.data;
}

export async function downloadReport(reportId: string): Promise<Blob> {
  const response = await http.get(`/reports/download/${reportId}`, {
    responseType: 'blob',
  });
  return response.data;
}

export async function getReportHistory(): Promise<ApiReportHistoryResponse> {
  const response = await http.get('/reports/history');
  return response.data;
}

export async function deleteReport(reportId: string): Promise<{ success: boolean; message: string }> {
  const response = await http.delete(`/reports/${reportId}`);
  return response.data;
}

export async function exportData(request: any, signal?: AbortSignal): Promise<any> {
  const response = await http.post(
    '/reports/export-data',
    request,
    { signal, headers: { 'Content-Type': 'application/json' } }
  );
  return response.data;
}

// Download helper that triggers browser download
export async function downloadReportFile(reportId: string, filename: string): Promise<void> {
  const blob = await downloadReport(reportId);
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
