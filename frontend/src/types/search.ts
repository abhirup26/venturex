export interface SearchResult {
  id: string;
  title: string;
  subtitle: string;
  route: string;
}

export interface SearchGroup {
  kind: "customers" | "products" | "orders" | "recommendations" | "reports" | "cities" | "metrics" | "insights";
  label: string;
  results: SearchResult[];
}

export interface SearchData {
  query: string;
  groups: SearchGroup[];
  total: number;
  min_query_length: number;
}
