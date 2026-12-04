import { useState } from "react";
import { DistributionCharts, HistoryCharts } from "./components/Charts.jsx";
import FilterBar from "./components/FilterBar.jsx";
import FleetMap from "./components/FleetMap.jsx";
import Header from "./components/Header.jsx";
import KpiGrid from "./components/KpiGrid.jsx";
import VehicleTable from "./components/VehicleTable.jsx";
import ZonesPanel from "./components/ZonesPanel.jsx";
import { DEFAULT_FILTERS } from "./lib/api.js";
import { useDashboard } from "./lib/useDashboard.js";

export default function App({ loader }) {
  const [filters, setFilters] = useState(DEFAULT_FILTERS);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [focus, setFocus] = useState(null);
  const { data, error, loading, refresh } = useDashboard(filters, {
    autoRefresh,
    ...(loader ? { loader } : {}),
  });

  return (
    <div className="app">
      <Header
        ingestion={data?.ingestion}
        autoRefresh={autoRefresh}
        onToggleAuto={() => setAutoRefresh((v) => !v)}
        onRefresh={refresh}
        loading={loading}
      />
      <FilterBar filters={filters} vehicleTypes={data?.vehicleTypes ?? []} onChange={setFilters} />

      {error && (
        <div className="alert" role="alert">
          Impossible de charger les données : {error.message}
          {data && " — affichage des dernières données reçues."}
        </div>
      )}

      {!data && !error && <p className="loading">Chargement de la flotte…</p>}

      {data && (
        <main>
          <KpiGrid kpis={data.overview.kpis} />
          <div className="map-row">
            <FleetMap vehicles={data.vehicles.items} zones={data.overview.recharge_zones} focus={focus} />
            <ZonesPanel zones={data.overview.recharge_zones}
                        onSelect={(z) => setFocus({ lat: z.lat, lon: z.lon, zoom: 16, at: Date.now() })} />
          </div>
          <div className="charts">
            <DistributionCharts overview={data.overview} />
            <HistoryCharts points={data.timeseries} error={data.historyError} />
          </div>
          <VehicleTable
            vehicles={data.vehicles.items}
            total={data.vehicles.count}
            onSelect={(v) => setFocus({ lat: v.lat, lon: v.lon, zoom: 18, at: Date.now() })}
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
