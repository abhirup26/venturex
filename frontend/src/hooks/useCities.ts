import { useEffect, useState } from "react";

import { errorMessage } from "@/services/api";
import { fetchCities } from "@/services/dashboard";
import type { CityOption } from "@/types/api";

interface CitiesState {
  cities: CityOption[];
  loading: boolean;
  error: string | null;
}

// Options are static reference data. One shared request serves every filter bar
// on every page; a failed request is not cached so Retry/reload can fetch it.
let cachedCities: CityOption[] | null = null;
let pendingCities: Promise<CityOption[]> | null = null;

function loadCities(): Promise<CityOption[]> {
  if (cachedCities) return Promise.resolve(cachedCities);
  if (!pendingCities) {
    pendingCities = fetchCities()
      .then((data) => {
        const sorted = [...data.cities].sort((a, b) => a.name.localeCompare(b.name));
        cachedCities = sorted;
        return sorted;
      })
      .finally(() => {
        pendingCities = null;
      });
  }
  return pendingCities;
}

export function useCities(): CitiesState {
  const [state, setState] = useState<CitiesState>(() => ({
    cities: cachedCities ?? [],
    loading: cachedCities === null,
    error: null,
  }));

  useEffect(() => {
    let active = true;
    if (cachedCities) return;
    loadCities()
      .then((cities) => {
        if (active) setState({ cities, loading: false, error: null });
      })
      .catch((error: unknown) => {
        if (active) {
          setState({ cities: [], loading: false, error: errorMessage(error) });
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return state;
}
