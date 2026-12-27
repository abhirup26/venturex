import { getJson, http } from "@/services/api";
import type { SettingsData, WorkspaceSettings } from "@/types/settings";

export function getSettings(signal?: AbortSignal): Promise<SettingsData> {
  return getJson<SettingsData>("/settings", undefined, signal);
}

export async function saveSettings(
  settings: WorkspaceSettings,
  signal?: AbortSignal
): Promise<SettingsData> {
  const response = await http.put("/settings", settings, {
    signal,
    headers: { "Content-Type": "application/json" },
  });
  return response.data.data as SettingsData;
}
