import { useEffect, useState } from "react";

import { errorMessage, getJson } from "@/services/api";
import type { CategoriesData } from "@/types/api";

interface CategoriesState {
  categories: string[];
  loading: boolean;
  error: string | null;
}

export function useCategories(): CategoriesState {
  const [state, setState] = useState<CategoriesState>({
    categories: [],
    loading: true,
    error: null,
  });

  useEffect(() => {
    let active = true;

    getJson<CategoriesData>("/products/categories")
      .then((data) => {
        if (!active) return;
        setState({
          categories: data.categories
            .map((row) => row.category)
            .sort((a, b) => a.localeCompare(b)),
          loading: false,
          error: null,
        });
      })
      .catch((error: unknown) => {
        if (!active) return;
        setState({ categories: [], loading: false, error: errorMessage(error) });
      });

    return () => {
      active = false;
    };
  }, []);

  return state;
}
