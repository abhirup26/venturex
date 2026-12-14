import { useEffect, useState } from "react";

import { errorMessage } from "@/services/api";
import { fetchCities } from "@/services/dashboard";
import type { CityOption } from "@/types/api";

interface CitiesState {
  cities: CityOption[];
  loading: boolean;
  error: string | null;
}

export function useCities(): CitiesState {
  const [state, setState] = useState<CitiesState>({
    cities: [],
    loading: true,
    error: null,
  });

  useEffect(() => {
    let active = true;

    fetchCities()
      .then((data) => {
        if (!active) return;
        setState({
          cities: [...data.cities].sort((a, b) => a.name.localeCompare(b.name)),
          loading: false,
          error: null,
        });
      })
      .catch((error: unknown) => {
        if (!active) return;
        setState({ cities: [], loading: false, error: errorMessage(error) });
      });

    return () => {
      active = false;
    };
  }, []);

  return state;
}
