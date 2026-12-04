import { lazy, Suspense, useState } from "react";
import FilterBar from "./components/FilterBar.jsx";
import Header from "./components/Header.jsx";
import KpiGrid from "./components/KpiGrid.jsx";
import VehicleTable from "./components/VehicleTable.jsx";
import ZonesPanel from "./components/ZonesPanel.jsx";
import { DEFAULT_FILTERS, filtersToParams } from "./lib/api.js";
import { useDashboard } from "./lib/useDashboard.js";

// Leaflet et Recharts pèsent l'essentiel du bundle : chargés à part, après le premier rendu
const FleetMap = lazy(() => import("./components/FleetMap.jsx"));
const DistributionCharts = lazy(() =>
  import("./components/Charts.jsx").then((m) => ({ default: m.DistributionCharts })));
const HistoryCharts = lazy(() =>
  import("./components/Charts.jsx").then((m) => ({ default: m.HistoryCharts })));

function PanelPlaceholder({ label, className = "" }) {
  return <div className={`panel placeholder ${className}`} aria-busy="true">{label}</div>;
}

export default function App({ loader }) {
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [focus, setFocus] = useState(null);
  const [selectedZoneId, setSelectedZoneId] = useState(null);
  const { data, error, loading, origin, refresh, simulateCollection } = useDashboard(filters, {
    autoRefresh,
    ...(loader ? { loader } : {}),
  });
  const refreshing = loading && Boolean(data);

  return (
    <div className="app">
      <Header
        ingestion={data?.ingestion}
        autoRefresh={autoRefresh}
        onToggleAuto={() => setAutoRefresh((v) => !v)}
        onRefresh={refresh}
        loading={loading && origin === "refresh"}
      />
      {import.meta.env.DEV && simulateCollection && new URLSearchParams(window.location.search).has("simuler-collecte") && (
        <button type="button" className="btn dev-simulate" onClick={simulateCollection}>
          Simuler une collecte (dev)
        </button>
      )}
      <FilterBar filters={filters} vehicleTypes={data?.vehicleTypes ?? []} onChange={setFilters} />

      {error && (
        <div className="alert" role="alert">
          Impossible de charger les données : {error.message}
          {data && " — affichage des dernières données reçues."}
        </div>
      )}

      {!data && !error && <p className="loading">Chargement de la flotte…</p>}

      {data && (
        <main className={refreshing ? "is-refreshing" : ""} aria-busy={refreshing}>
          <KpiGrid kpis={data.overview.kpis} revision={data.ingestion?.finished_at ?? null}
                   scope={filtersToParams(filters).toString()} />
          <div className="map-row">
            <Suspense fallback={<PanelPlaceholder label="Chargement de la carte…" className="map-placeholder" />}>
              <FleetMap vehicles={data.vehicles.items} zones={data.overview.recharge_zones}
                        focus={focus} selectedZoneId={selectedZoneId} />
            </Suspense>
            <ZonesPanel zones={data.overview.recharge_zones} selectedId={selectedZoneId}
                        onSelect={(z) => {
                          setSelectedZoneId(z.zone_id);
                          setFocus({ lat: z.lat, lon: z.lon, zoom: 16, at: Date.now() });
                        }} />
          </div>
          <div className="charts">
            <Suspense fallback={<PanelPlaceholder label="Chargement des graphiques…" />}>
              <DistributionCharts overview={data.overview} />
              <HistoryCharts points={data.timeseries} error={data.historyError} />
            </Suspense>
          </div>
          <VehicleTable
            vehicles={data.vehicles.items}
            total={data.vehicles.count}
            onSelect={(v) => setFocus({ lat: v.lat, lon: v.lon, zoom: 18, at: Date.now() })}
            onReset={() => setFilters(DEFAULT_FILTERS)}
          />
        </main>
      )}

      <footer className="footer">
        Données : Dott GBFS (free_bike_status) · météo Open-Meteo · disponibilité estimée
        (ni désactivé, ni réservé), sans garantie commerciale.
      </footer>
    </div>
  );
}
