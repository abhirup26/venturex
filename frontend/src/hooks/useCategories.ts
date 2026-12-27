import { useEffect, useState } from "react";

import { errorMessage, getJson } from "@/services/api";
import type { CategoriesData } from "@/types/api";

interface CategoriesState {
  categories: string[];
  loading: boolean;
  error: string | null;
}

let cachedCategories: string[] | null = null;
let pendingCategories: Promise<string[]> | null = null;

function loadCategories(): Promise<string[]> {
  if (cachedCategories) return Promise.resolve(cachedCategories);
  if (!pendingCategories) {
    pendingCategories = getJson<CategoriesData>("/products/categories")
      .then((data) => {
        const sorted = data.categories
          .map((row) => row.category)
          .sort((a, b) => a.localeCompare(b));
        cachedCategories = sorted;
        return sorted;
      })
      .finally(() => {
        pendingCategories = null;
      });
  }
  return pendingCategories;
}

export function useCategories(): CategoriesState {
  const [state, setState] = useState<CategoriesState>(() => ({
    categories: cachedCategories ?? [],
    loading: cachedCategories === null,
    error: null,
  }));

  useEffect(() => {
    let active = true;
    if (cachedCategories) return;
    loadCategories()
      .then((categories) => {
        if (active) setState({ categories, loading: false, error: null });
      })
      .catch((error: unknown) => {
        if (active) {
          setState({ categories: [], loading: false, error: errorMessage(error) });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return state;
}
