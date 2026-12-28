// Data Intelligence API: dataset catalogue, registry and file upload.

import { getJson, http, postJson } from "@/services/api";

export interface DataCategory {
  key: string;
  label: string;
  description: string;
}

export interface DatasetOption {
  table: string;
  category: string;
  description: string;
  required_columns: string[];
  optional_columns: string[];
}

export interface DatasetCatalogue {
  categories: DataCategory[];
  datasets: Record<string, DatasetOption>;
  formats: string[];
  max_file_bytes: number;
}

export interface DatasetSummary {
  id: number;
  name: string;
  category: string;
  data_type: string;
  format: string;
  status: string;
  owner_type: string;
  licence: string | null;
  version_count: number;
  latest_version: {
    id: number;
    version: string;
    status: string;
    row_count: number | null;
    created_at: string;
  } | null;
  latest_quality: {
    id: number;
    score: number | null;
    status: string;
    created_at: string;
  } | null;
}

export interface DatasetList {
  org_id: number;
  datasets: DatasetSummary[];
}

export interface UploadReport {
  status: string;
  job_id: number;
  dataset_version_id: number;
  dataset: string;
  table: string;
  category: string;
  quality: {
    score: number | null;
    grade: string | null;
    components: Record<string, number> | null;
  };
  rows: {
    rows_read: number;
    rows_valid: number;
    rows_invalid: number;
    rows_duplicate: number;
    rejected: Array<{
      row: number | null;
      fields: string[];
      message: string;
      raw_value?: string;
      approximate?: boolean;
    }>;
  };
  inserted: number;
  skipped: number;
  detected_columns: string[];
  column_mapping: Record<string, string>;
  unknown_columns_ignored: string[];
  limitations: string[];
}

export interface UploadFailure {
  status: "failed";
  job_id: number;
  code: string;
  message: string;
  details?: Record<string, unknown> | null;
}

export type UploadResult = UploadReport | UploadFailure;

export function getCatalogue() {
  return getJson<DatasetCatalogue>("/datasets/catalogue");
}

export function listDatasets() {
  return getJson<DatasetList>("/datasets");
}

export function createDataset(payload: {
  name: string;
  category: string;
  data_type: string;
  owner_type?: string;
  licence?: string | null;
}) {
  return postJson<DatasetSummary>("/datasets", payload);
}

export async function uploadDatasetFile(
  datasetId: number,
  file: File
): Promise<UploadResult> {
  const form = new FormData();
  form.append("file", file);
  const response = await http.post<{ data: UploadResult }>(
    `/datasets/${datasetId}/upload`,
    form,
    { headers: { "Content-Type": "multipart/form-data" } }
  );
  return response.data.data;
}
