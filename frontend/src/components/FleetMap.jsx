import { useEffect, useState } from "react";
import { CircleMarker, MapContainer, Popup, Rectangle, TileLayer, useMap } from "react-leaflet";
import { Line, LineChart, ResponsiveContainer, Tooltip, YAxis } from "recharts";
import "leaflet/dist/leaflet.css";
import { loadVehicleHistory } from "../lib/api.js";
import {
  LEVEL_COLORS,
  LEVEL_LABELS,
  STATUS_LABELS,
  formatAge,
  formatNumber,
  formatTime,
} from "../lib/format.js";

const PARIS = [48.8566, 2.3522];
const HALF_CELL = 0.0025;

function FlyTo({ target }) {
  const map = useMap();
  useEffect(() => {
    if (target) map.flyTo([target.lat, target.lon], target.zoom ?? 16, { duration: 0.8 });
  }, [map, target]);
  return null;
}

function VehicleDetail({ vehicle }) {
  const [history, setHistory] = useState({ points: null, error: null });

  useEffect(() => {
    const controller = new AbortController();
    loadVehicleHistory(vehicle.vehicle_id, { signal: controller.signal })
      .then((body) => setHistory({ points: body.points, error: null }))
      .catch((error) => !controller.signal.aborted && setHistory({ points: [], error: error.message }));
    return () => controller.abort();
  }, [vehicle.vehicle_id]);

  return (
    <div className="vehicle-popup">
      <strong style={{ color: LEVEL_COLORS[vehicle.battery_level] }}>
        {formatNumber(vehicle.battery_pct, " %")} · {LEVEL_LABELS[vehicle.battery_level]}
      </strong>
      <dl>
        <dt>Autonomie</dt><dd>{formatNumber(vehicle.range_km, " km")}</dd>
        <dt>Statut</dt><dd>{STATUS_LABELS[vehicle.status]}</dd>
        <dt>Type</dt><dd>{vehicle.vehicle_type}</dd>
        <dt>Remontée</dt><dd>{formatAge(vehicle.last_reported)}{vehicle.is_stale ? " (périmée)" : ""}</dd>
        <dt>ID</dt><dd className="mono">{vehicle.vehicle_id.slice(0, 13)}…</dd>
      </dl>
      <p className="popup-sub">Batterie sur 24 h (Cassandra)</p>
      {history.points === null && <p className="popup-sub">Chargement…</p>}
      {history.error && <p className="popup-sub">Historique indisponible</p>}
      {history.points?.length > 1 && (
        <div style={{ width: 220, height: 70 }}>
          <ResponsiveContainer>
            <LineChart data={history.points}>
              <YAxis domain={[0, 100]} hide />
              <Tooltip labelFormatter={(_, p) => formatTime(p?.[0]?.payload?.captured_at)}
                       formatter={(v) => [`${v} %`, "Batterie"]} />
              <Line type="monotone" dataKey="battery_pct" stroke="#e8ff5a" dot={false} strokeWidth={2} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      {history.points?.length === 1 && <p className="popup-sub">Un seul point pour l'instant.</p>}
    </div>
  );
}

export default function FleetMap({ vehicles, zones, focus }) {
  return (
    <section className="panel map-panel" aria-label="Carte des véhicules">
      <MapContainer center={PARIS} zoom={12} preferCanvas className="map">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          className="tiles-dark"
        />
        {zones.map((z) => (
          <Rectangle key={z.zone_id}
                     bounds={[[z.lat - HALF_CELL, z.lon - HALF_CELL], [z.lat + HALF_CELL, z.lon + HALF_CELL]]}
                     pathOptions={{ color: "#e8ff5a", weight: 1.5, dashArray: "4 4", fillOpacity: 0.06 }} />
        ))}
        {vehicles.map((v) => (
          <CircleMarker key={v.vehicle_id} center={[v.lat, v.lon]} radius={v.battery_level === "critical" ? 4.5 : 3}
                        pathOptions={{ color: LEVEL_COLORS[v.battery_level], fillOpacity: 0.85, weight: 0.5 }}>
            <Popup><VehicleDetail vehicle={v} /></Popup>
          </CircleMarker>
        ))}
        <FlyTo target={focus} />
      </MapContainer>
      <ul className="legend" aria-label="Légende batterie">
        {["critical", "low", "ok"].map((level) => (
          <li key={level}><span style={{ background: LEVEL_COLORS[level] }} />{LEVEL_LABELS[level]}</li>
        ))}
        <li><span className="legend-zone" />Zone de recharge</li>
      </ul>
    </section>
  );
}
