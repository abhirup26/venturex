import { getJson } from "@/services/api";
import type { SearchData } from "@/types/search";

export function globalSearch(
  query: string,
  signal?: AbortSignal,
  limit = 5
): Promise<SearchData> {
  return getJson<SearchData>("/search", { q: query, limit }, signal);
}
