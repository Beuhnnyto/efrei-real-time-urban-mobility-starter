import { useCallback, useEffect, useRef, useState } from "react";
import { loadDashboard } from "./api.js";

export const REFRESH_MS = 60_000;

/**
 * Charge les données du dashboard, recharge quand les filtres changent et,
 * si l'actualisation automatique est active, toutes les REFRESH_MS.
 */
export function useDashboard(filters, { autoRefresh = true, loader = loadDashboard } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: true });
  const controller = useRef(null);

  const refresh = useCallback(async () => {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setState((s) => ({ ...s, loading: true }));
    try {
      const data = await loader(filters, { signal: current.signal });
      if (!current.signal.aborted) setState({ data, error: null, loading: false });
    } catch (error) {
      if (!current.signal.aborted) setState((s) => ({ ...s, error, loading: false }));
    }
  }, [filters, loader]);

  useEffect(() => {
    refresh();
    return () => controller.current?.abort();
  }, [refresh]);

  useEffect(() => {
    if (!autoRefresh) return undefined;
    const id = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(id);
  }, [autoRefresh, refresh]);

  return { ...state, refresh };
}
