import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import ActivityPanel from "./components/ActivityPanel.jsx";
import DataPanel from "./components/DataPanel.jsx";
import FilterBar from "./components/FilterBar.jsx";
import Header from "./components/Header.jsx";
import KpiGrid from "./components/KpiGrid.jsx";
import RouteLine from "./components/RouteLine.jsx";
import VehicleTable from "./components/VehicleTable.jsx";
import { DEFAULT_FILTERS, filtersToParams, loadReference } from "./lib/api.js";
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

function SectionHead({ id, title, children }) {
  return (
    <div className="section-head">
      <h2 id={`${id}-title`}>{title}</h2>
      {children && <p>{children}</p>}
    </div>
  );
}

export default function App({ loader, referenceLoader = loadReference }) {
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [focus, setFocus] = useState(null);
  const [selectedZoneId, setSelectedZoneId] = useState(null);
  const [reference, setReference] = useState({ geofencing: null, pricing: [] });
  const { data, error, loading, origin, refresh, simulateCollection } = useDashboard(filters, {
    autoRefresh,
    ...(loader ? { loader } : {}),
  });
  const refreshing = loading && Boolean(data);

  useEffect(() => {
    const controller = new AbortController();
    referenceLoader({ signal: controller.signal }).then(setReference).catch(() => {});
    return () => controller.abort();
  }, [referenceLoader]);

  // Référence stable : la carte (mémoïsée) ne se re-rend pas quand la page défile
  const selectZone = useCallback((zone) => {
    setSelectedZoneId(zone.zone_id);
    setFocus({ lat: zone.lat, lon: zone.lon, zoom: 16, at: Date.now() });
  }, []);

  return (
    <div className="app" id="top">
      <div className="topbar">
        <Header data={data} autoRefresh={autoRefresh}
                onToggleAuto={() => setAutoRefresh((v) => !v)} onRefresh={refresh}
                loading={loading && origin === "refresh"} />
        <FilterBar filters={filters} vehicleTypes={data?.vehicleTypes ?? []} onChange={setFilters} />
      </div>
      {import.meta.env.DEV && simulateCollection && new URLSearchParams(window.location.search).has("simuler-collecte") && (
        <button type="button" className="btn dev-simulate" onClick={simulateCollection}>
          Simuler une collecte (dev)
        </button>
      )}

      {error && (
        <div className="alert" role="alert">
          Impossible de charger les données : {error.message}
          {data && " — affichage des dernières données reçues."}
        </div>
      )}

      {!data && !error && <p className="loading">Chargement de la flotte…</p>}

      {data && (
        <main className={refreshing ? "is-refreshing" : ""} aria-busy={refreshing}>
          <RouteLine route={data.overview.route} selectedZoneId={selectedZoneId} onSelect={selectZone} />

          <div className="workbench">
            <Suspense fallback={<PanelPlaceholder label="Chargement de la carte…" className="map-placeholder" />}>
              <FleetMap vehicles={data.vehicles.items} zones={data.overview.recharge_zones}
                        route={data.overview.route} geofencing={reference.geofencing} focus={focus}
                        selectedZoneId={selectedZoneId} onSelectZone={selectZone} />
            </Suspense>
            {/* Panneau à défilement interne, de la hauteur de la carte : KPI, activité puis graphiques */}
            <aside className="side" aria-label="Indicateurs et graphiques">
              <KpiGrid kpis={data.overview.kpis} revision={data.ingestion?.finished_at ?? null}
                       scope={filtersToParams(filters).toString()} />
              <ActivityPanel activity={data.overview.activity} parking={data.overview.parking}
                             distribution={data.overview.battery_distribution} />
              <section id="historique" className="side-section" aria-labelledby="historique-title">
                <SectionHead id="historique" title="Historique et répartition">
                  Séries Cassandra (une collecte toutes les 5 min) et répartition de la sélection.
                </SectionHead>
                <div className="charts">
                  <Suspense fallback={<PanelPlaceholder label="Chargement des graphiques…" />}>
                    <HistoryCharts points={data.timeseries} error={data.historyError} />
                    <DistributionCharts overview={data.overview} />
                  </Suspense>
                </div>
              </section>
            </aside>
          </div>

          <section id="donnees" className="section" aria-labelledby="donnees-title">
            <SectionHead id="donnees" title="Véhicules et données">
              Liste triée par batterie croissante ; ce que le flux public permet, et ne permet pas, de savoir.
            </SectionHead>
            <VehicleTable
              vehicles={data.vehicles.items}
              total={data.vehicles.count}
              onSelect={(v) => setFocus({ lat: v.lat, lon: v.lon, zoom: 18, at: Date.now() })}
              onReset={() => setFilters(DEFAULT_FILTERS)}
            />
            <DataPanel ingestion={data.ingestion} pricing={reference.pricing} />
          </section>
        </main>
      )}

      <footer className="footer">
        Données Dott GBFS et Open-Meteo · disponibilité estimée, sans garantie commerciale · projet EFREI M2 DE2.
      </footer>
    </div>
  );
}
