import { act, renderHook, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, DEFAULT_FILTERS, filtersToParams, getJson, loadDashboard, loadVehicleHistory } from "./api.js";
import {
  batteryColor,
  batteryLevel,
  formatAge,
  formatNumber,
  formatTime,
  freshness,
  LEVEL_COLORS,
} from "./format.js";
import { REFRESH_MS, simulatedCollection, useDashboard } from "./useDashboard.js";

const NOW = new Date("2026-12-04T10:00:00Z").getTime();

describe("format", () => {
  it("classe la batterie avec les mêmes seuils que le backend", () => {
    expect(batteryLevel(19.9)).toBe("critical");
    expect(batteryLevel(20)).toBe("low");
    expect(batteryLevel(39.9)).toBe("low");
    expect(batteryLevel(40)).toBe("ok");
    expect(batteryLevel(null)).toBe("unknown");
    expect(batteryLevel(Number.NaN)).toBe("unknown");
    expect(batteryColor(5)).toBe(LEVEL_COLORS.critical);
  });

  it("formate nombres, heures et âges", () => {
    expect(formatNumber(4856)).toMatch(/4\s?856/);
    expect(formatNumber(53.5, " %")).toBe("53,5 %");
    expect(formatNumber(null)).toBe("—");
    expect(formatTime(null)).toBe("—");
    expect(formatTime("2026-12-04T10:00:00Z")).toMatch(/\d{2}:\d{2}/);
    expect(formatAge(null)).toBe("jamais");
    expect(formatAge("2026-12-04T09:59:30Z", NOW)).toBe("il y a 30 s");
    expect(formatAge("2026-12-04T09:48:00Z", NOW)).toBe("il y a 12 min");
    expect(formatAge("2026-12-04T07:00:00Z", NOW)).toBe("il y a 3 h");
  });

  it("qualifie la fraîcheur de la dernière ingestion", () => {
    expect(freshness(null, NOW)).toBe("stale");
    expect(freshness("2026-12-04T09:55:00Z", NOW)).toBe("fresh");
    expect(freshness("2026-12-04T09:40:00Z", NOW)).toBe("late");
    expect(freshness("2026-12-04T08:00:00Z", NOW)).toBe("stale");
  });
});

function jsonResponse(body, status = 200) {
  return { ok: status < 400, status, json: async () => body };
}

describe("api", () => {
  it("n'envoie que les filtres actifs", () => {
    expect(filtersToParams(DEFAULT_FILTERS).toString()).toBe("");
    const params = filtersToParams({
      ...DEFAULT_FILTERS,
      batteryMin: 10,
      batteryMax: 20,
      rangeMinKm: 5,
      availability: "available",
      vehicleType: "dott_bicycle",
    });
    expect(Object.fromEntries(params)).toEqual({
      battery_min: "10",
      battery_max: "20",
      range_min_km: "5",
      availability: "available",
      vehicle_type: "dott_bicycle",
    });
  });

  it("remonte les erreurs structurées de l'API", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(
      jsonResponse({ error: { code: "postgres_unavailable", message: "postgres indisponible" } }, 503),
    );
    await expect(getJson("/api/kpis", { fetchImpl })).rejects.toMatchObject({
      status: 503,
      code: "postgres_unavailable",
      message: "postgres indisponible",
    });
    const notJson = vi.fn().mockResolvedValue({ ok: false, status: 502, json: async () => { throw new Error(); } });
    const error = await getJson("/x", { fetchImpl: notJson }).catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("Erreur HTTP 502");
  });

  it("charge le dashboard et tolère un historique Cassandra indisponible", async () => {
    const fetchImpl = vi.fn(async (url) => {
      if (url.startsWith("/api/timeseries")) return jsonResponse({ error: { message: "cassandra indisponible" } }, 503);
      if (url.startsWith("/api/ingestion")) return jsonResponse({}, 404);
      if (url.startsWith("/api/vehicle-types")) return jsonResponse([{ vehicle_type: "t" }]);
      if (url.startsWith("/api/vehicles")) return jsonResponse({ count: 0, items: [] });
      return jsonResponse({ kpis: {} });
    });
    const data = await loadDashboard({ ...DEFAULT_FILTERS, batteryMax: 20 }, { fetchImpl });
    expect(fetchImpl).toHaveBeenCalledWith("/api/overview?battery_max=20", expect.anything());
    expect(data.timeseries).toEqual([]);
    expect(data.historyError).toBe("cassandra indisponible");
    expect(data.ingestion).toBeNull();
    expect(data.vehicleTypes).toHaveLength(1);
  });

  it("charge la série temporelle quand elle est disponible", async () => {
    const fetchImpl = vi.fn(async (url) =>
      url.startsWith("/api/timeseries") ? jsonResponse({ points: [{ total: 1 }] }) : jsonResponse({ items: [] }),
    );
    const data = await loadDashboard(DEFAULT_FILTERS, { fetchImpl });
    expect(fetchImpl).toHaveBeenCalledWith("/api/overview", expect.anything());
    expect(data.timeseries).toEqual([{ total: 1 }]);
    expect(data.historyError).toBeNull();
  });

  it("échoue si l'état courant est indisponible", async () => {
    const down = vi.fn(async (url) => (url.startsWith("/api/overview") ? jsonResponse({}, 503) : jsonResponse({})));
    await expect(loadDashboard(DEFAULT_FILTERS, { fetchImpl: down })).rejects.toBeInstanceOf(ApiError);
    const vehiclesDown = vi.fn(async (url) => (url.startsWith("/api/vehicles") ? jsonResponse({}, 500) : jsonResponse({})));
    await expect(loadDashboard(DEFAULT_FILTERS, { fetchImpl: vehiclesDown })).rejects.toMatchObject({ status: 500 });
  });

  it("encode l'identifiant pour l'historique véhicule", async () => {
    const fetchImpl = vi.fn().mockResolvedValue(jsonResponse({ points: [] }));
    await loadVehicleHistory("a/b", { fetchImpl });
    expect(fetchImpl.mock.calls[0][0]).toBe("/api/vehicles/a%2Fb/history?hours=24");
  });
});

describe("useDashboard", () => {
  afterEach(() => vi.useRealTimers());

  it("charge, expose les erreurs puis se rafraîchit périodiquement", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const loader = vi.fn().mockResolvedValueOnce({ ok: 1 }).mockRejectedValueOnce(new Error("boom"));
    const { result } = renderHook(() => useDashboard(DEFAULT_FILTERS, { loader }));
    await waitFor(() => expect(result.current.data).toEqual({ ok: 1 }));
    expect(result.current.loading).toBe(false);

    await act(async () => {
      vi.advanceTimersByTime(REFRESH_MS);
    });
    await waitFor(() => expect(result.current.error?.message).toBe("boom"));
    expect(result.current.data).toEqual({ ok: 1 }); // dernières données conservées
  });

  it("n'active pas de minuterie sans actualisation automatique", async () => {
    const loader = vi.fn().mockResolvedValue({ ok: 1 });
    const spy = vi.spyOn(globalThis, "setInterval");
    const { result } = renderHook(() => useDashboard(DEFAULT_FILTERS, { loader, autoRefresh: false }));
    await waitFor(() => expect(result.current.data).toEqual({ ok: 1 }));
    expect(spy).not.toHaveBeenCalledWith(expect.any(Function), REFRESH_MS);
    await act(() => result.current.refresh());
    expect(loader).toHaveBeenCalledTimes(2);
    spy.mockRestore();
  });
});

describe("origine du chargement et simulation", () => {
  it("distingue premier chargement, filtres et actualisation", async () => {
    const sample = { ingestion: { finished_at: "2026-01-01T00:00:00Z" }, overview: { kpis: { critical: 1 } } };
    const loader = vi.fn().mockResolvedValue(sample);
    const { result, rerender } = renderHook(({ f }) => useDashboard(f, { loader, autoRefresh: false }),
      { initialProps: { f: DEFAULT_FILTERS } });
    await waitFor(() => expect(result.current.data).toEqual(sample));
    expect(result.current.origin).toBe("refresh");
    rerender({ f: { ...DEFAULT_FILTERS, batteryMax: 20 } });
    await waitFor(() => expect(result.current.origin).toBe("filters"));
    await act(() => result.current.refresh());
    expect(result.current.origin).toBe("refresh");
    expect(typeof result.current.simulateCollection).toBe("function");
    act(() => result.current.simulateCollection());
    expect(result.current.data.overview.kpis.critical).toBe(8);
  });

  it("simule une collecte plausible sans toucher aux autres données", () => {
    const data = { ingestion: { finished_at: "2026-01-01T00:00:00Z" }, vehicles: { count: 1 },
                   overview: { kpis: { available: 5, critical: 3, avg_battery_pct: null, total: 9 } } };
    const next = simulatedCollection(data);
    expect(next.ingestion.finished_at).not.toBe(data.ingestion.finished_at);
    expect(next.overview.kpis).toEqual({ available: 0, critical: 10, avg_battery_pct: null, total: 9 });
    expect(next.vehicles).toBe(data.vehicles);
  });
});
