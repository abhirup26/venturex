// One serializer for every module that reads the global filters.
import type { ApiParams, FilterState } from "@/types/api";

export function toFilterParams(filters: FilterState): ApiParams {
  const params: ApiParams = {};
  if (filters.startDate) params.start_date = filters.startDate;
  if (filters.endDate) params.end_date = filters.endDate;
  if (filters.cityId) params.city_id = Number(filters.cityId);
  if (filters.category) params.category = filters.category;
  if (filters.orderStatus) params.order_status = filters.orderStatus;
  return params;
}

// Recommendations endpoints use `category` for recommendation category, so
// they accept dates only from the global filter state.
export function toDateFilterParams(filters: FilterState): ApiParams {
  const params: ApiParams = {};
  if (filters.startDate) params.start_date = filters.startDate;
  if (filters.endDate) params.end_date = filters.endDate;
  return params;
}
