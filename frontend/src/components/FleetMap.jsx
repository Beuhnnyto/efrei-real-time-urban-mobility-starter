import L from "leaflet";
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
import { prefersReducedMotion } from "../lib/motion.js";
import { PALETTE } from "../theme.js";

const PARIS = [48.8566, 2.3522];
// Les ~5 000 points restent sur canvas (preferCanvas) ; les 10 zones passent en SVG pour
// que leur contour soit stylable et animable en CSS (className ignoré par le canvas).
const ZONE_RENDERER = L.svg({ padding: 0.5 });
const HALF_CELL = 0.0025;
// Sur écran tactile, un doigt fait défiler la page (sinon la carte pleine largeur la
// bloque) ; le zoom se fait au pincement, centré sur les doigts
const COARSE_POINTER = typeof window !== "undefined" && typeof window.matchMedia === "function"
  && window.matchMedia("(pointer: coarse)").matches;

function FlyTo({ target }) {
  const map = useMap();
  useEffect(() => {
    if (!target) return;
    const center = [target.lat, target.lon];
    const zoom = target.zoom ?? 16;
    if (prefersReducedMotion()) {
      map.setView(center, zoom, { animate: false });
      return undefined;
    }
    // Pendant le vol, Leaflet agrandit les couches vectorielles au lieu de les redessiner
    // (points flous, pointillés épais) : on les masque puis on les ramène, nettes, à l'arrivée
    const container = map.getContainer();
    const land = () => container.classList.remove("is-flying");
    container.classList.add("is-flying");
    map.once("moveend", land);
    map.flyTo(center, zoom, { duration: 0.8 });
    return () => {
      map.off("moveend", land);
      land();
    };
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
              <Line type="monotone" dataKey="battery_pct" stroke={PALETTE.accent} dot={false}
                    strokeWidth={2} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      {history.points?.length === 1 && <p className="popup-sub">Un seul point pour l'instant.</p>}
    </div>
  );
}

export default function FleetMap({ vehicles, zones, focus, selectedZoneId }) {
  return (
    <section className="panel map-panel" aria-label="Carte des véhicules">
      <MapContainer center={PARIS} zoom={12} preferCanvas className="map"
                    scrollWheelZoom={false} dragging={!COARSE_POINTER}>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          className="tiles-dark"
        />
        {zones.map((z) => {
          const active = z.zone_id === selectedZoneId;
          return (
            // La clé change avec l'état : Leaflet n'applique className qu'à la création
            <Rectangle key={`${z.zone_id}-${active}`} renderer={ZONE_RENDERER}
                       bounds={[[z.lat - HALF_CELL, z.lon - HALF_CELL], [z.lat + HALF_CELL, z.lon + HALF_CELL]]}
                       pathOptions={{
                         color: PALETTE.accent,
                         weight: active ? 2.5 : 1.5,
                         dashArray: "4 4",
                         fillOpacity: active ? 0.14 : 0.05,
                         className: active ? "zone-path is-active" : "zone-path",
                       }} />
          );
        })}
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
      <p className="map-hint">{COARSE_POINTER ? "Pincez pour zoomer · un doigt fait défiler la page" : "Boutons + / − pour zoomer"}</p>
    </section>
  );
}
