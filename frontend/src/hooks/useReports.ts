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

// Templates are static and history requests are deduplicated while in flight,
// so StrictMode remounts and quick re-navigation do not fire the same GET twice.
let templatesCache: ReportTemplate[] | null = null;
let templatesPromise: Promise<ReportTemplate[]> | null = null;
let historyPromise: Promise<any> | null = null;

function loadTemplatesOnce(): Promise<ReportTemplate[]> {
  if (templatesCache) return Promise.resolve(templatesCache);
  if (!templatesPromise) {
    templatesPromise = fetchReportTemplates()
      .then((templates) => {
        templatesCache = templates;
        return templates;
      })
      .finally(() => {
        templatesPromise = null;
      });
  }
  return templatesPromise;
}

function loadHistoryOnce(force = false): Promise<any> {
  if (force || !historyPromise) {
    const request = getReportHistory();
    historyPromise = request;
    const clear = () => {
      if (historyPromise === request) historyPromise = null;
    };
    request.then(clear, clear);
  }
  return historyPromise as Promise<any>;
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
  const historyRequestId = useRef(0);

  const setLoading = useCallback((loading: boolean) => {
    setState((s) => ({ ...s, loading, error: loading ? null : s.error }));
  }, []);

  const setError = useCallback((error: string | null) => {
    setState((s) => ({ ...s, error, loading: false }));
  }, []);

  const loadTemplates = useCallback(() => {
    setState((s) => ({ ...s, loading: true, error: null }));

    loadTemplatesOnce()
      .then((templates) => {
        if (!mountedRef.current) return;
        setState((s) => ({ ...s, templates, loading: false }));
      })
      .catch((error) => {
        if (!mountedRef.current || error.name === 'AbortError') return;
        setError(errorMessage(error));
      });
  }, [setError]);

  const requestHistory = useCallback((force: boolean) => {
    const requestId = ++historyRequestId.current;
    setState((s) => ({ ...s, loading: true, error: null }));

    loadHistoryOnce(force)
      .then((data) => {
        if (!mountedRef.current || requestId !== historyRequestId.current) return;
        setState((s) => ({ ...s, history: data.data.reports, loading: false }));
      })
      .catch((error) => {
        if (!mountedRef.current || requestId !== historyRequestId.current || error.name === 'AbortError') return;
        setError(errorMessage(error));
      });
  }, [setError]);

  const loadHistory = useCallback(() => requestHistory(false), [requestHistory]);

  const clearPreview = useCallback(() => {
    if (abortRef.current) abortRef.current.abort();
    setState((s) =>
      s.preview === null && s.generatedReport === null
        ? s
        : { ...s, preview: null, generatedReport: null, loading: false }
    );
  }, []);

  const fetchPreview = useCallback(
    (reportType: string, format: string, params?: any) => {
      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      setState((s) => ({ ...s, preview: null, generatedReport: null, loading: true, error: null }));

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
    [setError]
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
            requestHistory(true);
          } else {
            setError(data.message || 'Failed to delete report');
          }
        })
        .catch((error) => {
          if (!mountedRef.current || error.name === 'AbortError') return;
          setError(errorMessage(error));
        });
    },
    [setError, requestHistory]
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
    clearPreview,
    fetchPreview,
    generate,
    downloadReport: downloadReportFn,
    exportData: exportDataFn,
    deleteReport: deleteReportFn,
  };
}
