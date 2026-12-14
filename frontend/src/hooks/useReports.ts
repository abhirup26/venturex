// Hook for the Reports & Export module (Part 11)

import { useCallback, useEffect, useRef, useState } from 'react';

import {
  fetchReportTemplates,
  fetchReportPreview,
  generateReport,
  getReportHistory,
  deleteReport,
  downloadReportFile,
  exportData,
} from '@/services/reports';
import { errorMessage } from '@/services/api';
import type {
  ReportTemplate,
  ReportHistoryEntry,
  ReportPreview,
  ReportGenerateResponse,
  ReportType,
  ReportFormat,
} from '@/types/reports';

interface ReportsState {
  templates: ReportTemplate[];
  preview: ReportPreview | null;
  history: ReportHistoryEntry[];
  generatedReport: ReportGenerateResponse | null;
  loading: boolean;
  error: string | null;
}

const DEFAULT_STATE: ReportsState = {
  templates: [],
  preview: null,
  history: [],
  generatedReport: null,
  loading: false,
  error: null,
};

export function useReports() {
  const [state, setState] = useState<ReportsState>(DEFAULT_STATE);
  const mountedRef = useRef(true);
  const abortRef = useRef<AbortController | null>(null);

  const setLoading = useCallback((loading: boolean) => {
    setState((s) => ({ ...s, loading, error: loading ? null : s.error }));
  }, []);

  const setError = useCallback((error: string | null) => {
    setState((s) => ({ ...s, error, loading: false }));
  }, []);

  const loadTemplates = useCallback(() => {
    setState((s) => ({ ...s, loading: true, error: null }));

    fetchReportTemplates()
      .then((templates) => {
        if (!mountedRef.current) return;
        setState((s) => ({ ...s, templates, loading: false }));
      })
      .catch((error) => {
        if (!mountedRef.current || error.name === 'AbortError') return;
        setError(errorMessage(error));
      });
  }, [setError]);

  const loadHistory = useCallback(() => {
    setState((s) => ({ ...s, loading: true, error: null }));

    getReportHistory()
      .then((data) => {
        if (!mountedRef.current) return;
        setState((s) => ({ ...s, history: data.data.reports, loading: false }));
      })
      .catch((error) => {
        if (!mountedRef.current || error.name === 'AbortError') return;
        setError(errorMessage(error));
      });
  }, [setError]);

  const fetchPreview = useCallback(
    (reportType: string, format: string, params?: any) => {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setLoading(true);

      fetchReportPreview(reportType as ReportType, format as ReportFormat, params, controller.signal)
        .then((data) => {
          if (!mountedRef.current) return;
          setState((s) => ({ ...s, preview: data.data, generatedReport: null, loading: false, error: null }));
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === 'AbortError') return;
          setError(errorMessage(error));
        });
    },
    [setLoading, setError]
  );

  const generate = useCallback(
    (request: any) => {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setLoading(true);

      generateReport(request, controller.signal)
        .then((data) => {
          if (!mountedRef.current) return;
          setState((s) => ({ ...s, preview: null, generatedReport: data.data, loading: false, error: null }));
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === 'AbortError') return;
          setError(errorMessage(error));
        });
    },
    [setLoading, setError]
  );

  const downloadReportFn = useCallback(async (reportId: string, filename: string) => {
    try {
      await downloadReportFile(reportId, filename);
    } catch (error) {
      setError(errorMessage(error));
    }
  }, [setError]);

  const deleteReportFn = useCallback(
    (reportId: string) => {
      if (abortRef.current) abortRef.current.abort();

      deleteReport(reportId)
        .then((data) => {
          if (!mountedRef.current) return;
          if (data.success) {
            loadHistory();
          } else {
            setError(data.message || 'Failed to delete report');
          }
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === 'AbortError') return;
          setError(errorMessage(error));
        });
    },
    [setError, loadHistory]
  );

  const exportDataFn = useCallback(
    (request: any) => {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setLoading(true);

      exportData(request, controller.signal)
        .then((_data) => {
          if (!mountedRef.current) return;
          setState((s) => ({ ...s, preview: null, generatedReport: null, loading: false, error: null }));
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === 'AbortError') return;
          setError(errorMessage(error));
        });
    },
    [setLoading, setError]
  );

  useEffect(() => {
    mountedRef.current = true;
    loadTemplates();
    loadHistory();
    return () => {
      mountedRef.current = false;
      if (abortRef.current) abortRef.current.abort();
    };
  }, [loadTemplates, loadHistory]);

  return {
    templates: state.templates,
    preview: state.preview,
    history: state.history,
    generatedReport: state.generatedReport,
    loading: state.loading,
    error: state.error,
    loadTemplates,
    loadHistory,
    fetchPreview,
    generate,
    downloadReport: downloadReportFn,
    exportData: exportDataFn,
    deleteReport: deleteReportFn,
  };
}
