import { useCallback, useEffect, useRef, useState } from "react";
import { loadDashboard } from "./api.js";

export const REFRESH_MS = 60_000;

/**
 * Charge les données du dashboard, recharge quand les filtres changent et,
 * si l'actualisation automatique est active, toutes les REFRESH_MS.
 *
 * `origin` distingue un rechargement dû aux filtres ("filters") d'une
 * actualisation (bouton, minuterie ou premier chargement : "refresh") :
 * seul ce dernier cas anime le bouton « Actualiser ».
 */
export function useDashboard(filters, { autoRefresh = true, loader = loadDashboard } = {}) {
  const [state, setState] = useState({ data: null, error: null, loading: true, origin: "refresh" });
  const controller = useRef(null);
  const loaded = useRef(false);

  const load = useCallback(async (origin) => {
    controller.current?.abort();
    const current = new AbortController();
    controller.current = current;
    setState((s) => ({ ...s, loading: true, origin }));
    try {
      const data = await loader(filters, { signal: current.signal });
      if (!current.signal.aborted) {
        loaded.current = true;
        setState({ data, error: null, loading: false, origin });
      }
    } catch (error) {
      if (!current.signal.aborted) setState((s) => ({ ...s, error, loading: false }));
    }
  }, [filters, loader]);

  const refresh = useCallback(() => load("refresh"), [load]);

  useEffect(() => {
    // Tant qu'aucune donnée n'est arrivée, c'est un premier chargement (y compris
    // au double montage de StrictMode en développement)
    load(loaded.current ? "filters" : "refresh");
    return () => controller.current?.abort();
  }, [load]);

  useEffect(() => {
    if (!autoRefresh) return undefined;
    const id = setInterval(refresh, REFRESH_MS);
    return () => clearInterval(id);
  }, [autoRefresh, refresh]);

  // Développement uniquement : simule l'arrivée d'une collecte pour vérifier
  // l'animation (retiré du build de production par Vite)
  const simulateCollection = import.meta.env.DEV
    ? () => setState((s) => (s.data ? { ...s, data: simulatedCollection(s.data) } : s))
    : undefined;

  return { ...state, refresh, simulateCollection };
}

export function simulatedCollection(data) {
  const kpis = data.overview.kpis;
  const shift = (value, delta) => (Number.isFinite(value) ? Math.max(0, value + delta) : value);
  return {
    ...data,
    ingestion: { ...data.ingestion, finished_at: new Date().toISOString() },
    overview: {
      ...data.overview,
      kpis: {
        ...kpis,
        available: shift(kpis.available, -12),
        critical: shift(kpis.critical, 7),
        avg_battery_pct: shift(kpis.avg_battery_pct, -0.4),
      },
    },
  };
}
