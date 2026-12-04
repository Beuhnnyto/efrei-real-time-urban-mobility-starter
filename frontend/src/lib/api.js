export const DEFAULT_FILTERS = {
  batteryMin: 0,
  batteryMax: 100,
  rangeMinKm: 0,
  availability: "all",
  vehicleType: "",
  period: "24h",
};

export class ApiError extends Error {
  constructor(status, code, message) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

/** Convertit l'état des filtres en paramètres d'URL de l'API (valeurs neutres omises). */
export function filtersToParams(filters) {
  const params = new URLSearchParams();
  if (filters.batteryMin > 0) params.set("battery_min", String(filters.batteryMin));
  if (filters.batteryMax < 100) params.set("battery_max", String(filters.batteryMax));
  if (filters.rangeMinKm > 0) params.set("range_min_km", String(filters.rangeMinKm));
  if (filters.availability !== "all") params.set("availability", filters.availability);
  if (filters.vehicleType) params.set("vehicle_type", filters.vehicleType);
  return params;
}

export async function getJson(path, { fetchImpl = fetch, signal } = {}) {
  const response = await fetchImpl(path, { signal, headers: { Accept: "application/json" } });
  if (!response.ok) {
    let code = "http_error";
    let message = `Erreur HTTP ${response.status}`;
    try {
      const body = await response.json();
      code = body?.error?.code ?? code;
      message = body?.error?.message ?? message;
    } catch {
      /* corps non JSON : on garde le message générique */
    }
    throw new ApiError(response.status, code, message);
  }
  return response.json();
}

/** Charge en parallèle tout ce qu'affiche le dashboard. L'historique est optionnel. */
export async function loadDashboard(filters, options = {}) {
  const query = filtersToParams(filters).toString();
  const suffix = query ? `?${query}` : "";
  const [overview, vehicles, ingestion, types, timeseries] = await Promise.allSettled([
    getJson(`/api/overview${suffix}`, options),
    getJson(`/api/vehicles${suffix}`, options),
    getJson("/api/ingestion/latest", options),
    getJson("/api/vehicle-types", options),
    getJson(`/api/timeseries/fleet?period=${filters.period}`, options),
  ]);
  if (overview.status === "rejected") throw overview.reason;
  if (vehicles.status === "rejected") throw vehicles.reason;
  return {
    overview: overview.value,
    vehicles: vehicles.value,
    ingestion: ingestion.status === "fulfilled" ? ingestion.value : null,
    vehicleTypes: types.status === "fulfilled" ? types.value : [],
    timeseries: timeseries.status === "fulfilled" ? timeseries.value.points : [],
    historyError: timeseries.status === "rejected" ? timeseries.reason.message : null,
  };
}

/** Référentiels peu changeants (zones réglementées, tarif), chargés une fois. */
export async function loadReference(options = {}) {
  const [geofencing, system] = await Promise.allSettled([
    getJson("/api/geofencing", options),
    getJson("/api/system", options),
  ]);
  return {
    geofencing: geofencing.status === "fulfilled" ? geofencing.value : null,
    pricing: system.status === "fulfilled" ? system.value.pricing : [],
  };
}

export function loadParking({ south, west, north, east }, options = {}) {
  const params = new URLSearchParams({
    south: south.toFixed(5), west: west.toFixed(5), north: north.toFixed(5), east: east.toFixed(5),
  });
  return getJson(`/api/parking?${params}`, options);
}

export function loadVehicleHistory(vehicleId, options = {}) {
  return getJson(`/api/vehicles/${encodeURIComponent(vehicleId)}/history?hours=24`, options);
}
