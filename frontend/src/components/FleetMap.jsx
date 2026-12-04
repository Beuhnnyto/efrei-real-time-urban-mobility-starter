import L from "leaflet";
import { Layers, Minus, Plus } from "lucide-react";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { flushSync } from "react-dom";
import { createRoot } from "react-dom/client";
import {
  GeoJSON,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  Rectangle,
  TileLayer,
  useMap,
  useMapEvents,
} from "react-leaflet";
import { Line, LineChart, ResponsiveContainer, Tooltip, YAxis } from "recharts";
import "leaflet/dist/leaflet.css";
import { loadParking, loadVehicleHistory } from "../lib/api.js";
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

// Vue initiale : Paris intra-muros au zoom 13 (toute la zone de service reste accessible)
const PARIS = [48.8606, 2.3376];
const INITIAL_ZOOM = 13;
// Repli si les zones réglementées ne sont pas encore collectées (emprise mesurée le 04/12/2026)
const FALLBACK_BOUNDS = [[48.8146, 2.225], [48.925, 2.4702]];
const HALF_CELL = 0.0025;
const MIN_ZOOM = 12;
const MAX_ZOOM = 18;
const PARKING_ZOOM = 16;
const SLOW_ZONES_ZOOM = 14;
// Volumes (5 000 vélos, ~580 zones, places) sur canvas ; seuls la tournée et la zone
// sélectionnée, peu nombreuses et animées en CSS, passent en SVG
const SVG_RENDERER = L.svg({ padding: 0.5 });
const ZONES_RENDERER = L.canvas({ padding: 0.5 });

/** Forme + couleur : l'état ne repose pas sur la couleur seule. */
export function markerStyle(level) {
  // Hiérarchie : les critiques (anneaux) dominent, les corrects restent un semis discret
  if (level === "critical") {
    return { radius: 5, color: PALETTE.critical, weight: 2.4, fillColor: PALETTE.card, fillOpacity: 1 };
  }
  if (level === "low") {
    return { radius: 3.6, color: PALETTE.card, weight: 0.8, fillColor: PALETTE.low, fillOpacity: 0.95 };
  }
  if (level === "ok") {
    return { radius: 2.6, stroke: false, fillColor: PALETTE.ok, fillOpacity: 0.7 };
  }
  return { radius: 2.6, stroke: false, fillColor: PALETTE.neutral, fillOpacity: 0.6 };
}

export function zoneStyle(feature) {
  const kind = feature?.properties?.kind;
  if (kind === "service") {
    return { color: PALETTE.lineText, weight: 2, dashArray: "6 6", fill: false, interactive: false };
  }
  if (kind === "no_ride") {
    return { color: PALETTE.critical, weight: 1, opacity: 0.6, fillColor: PALETTE.critical,
             fillOpacity: 0.14, interactive: false };
  }
  return { stroke: false, fillColor: PALETTE.low, fillOpacity: 0.08, interactive: false };
}

function paddedBounds(bounds) {
  const [[s, w], [n, e]] = bounds;
  return [[s - 0.01, w - 0.015], [n + 0.01, e + 0.015]];
}

function FlyTo({ target }) {
  const map = useMap();
  useEffect(() => {
    if (!target) return undefined;
    const center = [target.lat, target.lon];
    const zoom = target.zoom ?? 16;
    if (prefersReducedMotion()) {
      map.setView(center, zoom, { animate: false });
      return undefined;
    }
    // Pendant le vol, Leaflet agrandit les couches vectorielles au lieu de les redessiner :
    // on les masque puis on les ramène, nettes, à l'arrivée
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

/** Zoom courant + places de stationnement de l'emprise visible quand on est assez près. */
function useViewport(showParking) {
  const [zoom, setZoom] = useState(13);
  const [spots, setSpots] = useState([]);
  const request = useRef(null);
  const map = useMapEvents({
    zoomend: () => setZoom(map.getZoom()),
    moveend: () => refresh(),
  });

  const refresh = () => {
    request.current?.abort();
    if (!showParking || map.getZoom() < PARKING_ZOOM) {
      setSpots([]);
      return;
    }
    const controller = new AbortController();
    request.current = controller;
    const b = map.getBounds();
    loadParking({ south: b.getSouth(), west: b.getWest(), north: b.getNorth(), east: b.getEast() },
                { signal: controller.signal })
      .then((body) => setSpots(body.items))
      .catch(() => {});
  };

  useEffect(refresh, [showParking]); // eslint-disable-line react-hooks/exhaustive-deps
  return { zoom, spots };
}

/**
 * Les vélos sont dessinés hors de React, sur un seul canvas : 5 000 composants React
 * réconciliés à chaque rendu de la page rendaient le défilement saccadé. Le calque n'est
 * reconstruit que lorsque la liste de véhicules change (nouvelle collecte ou filtre).
 */
function VehicleLayer({ vehicles }) {
  const map = useMap();
  const layer = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    layer.current = { group, renderer: L.canvas({ padding: 0.5 }) };
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const { group, renderer } = layer.current;
    group.clearLayers();
    for (const vehicle of vehicles) {
      const marker = L.circleMarker([vehicle.lat, vehicle.lon], { ...markerStyle(vehicle.battery_level), renderer });
      // Fiche React montée à l'ouverture seulement, démontée à la fermeture
      marker.bindPopup(() => {
        const element = document.createElement("div");
        const root = createRoot(element);
        flushSync(() => root.render(<VehicleDetail vehicle={vehicle} />));
        marker.once("popupclose", () => setTimeout(() => root.unmount()));
        return element;
      }, { minWidth: 240 });
      group.addLayer(marker);
    }
  }, [vehicles]);

  return null;
}

/** Places de stationnement de l'emprise visible, sur canvas, à partir du zoom 16. */
function ParkingLayer({ spots }) {
  const map = useMap();
  const layer = useRef(null);

  useEffect(() => {
    const group = L.layerGroup().addTo(map);
    layer.current = { group, renderer: L.canvas({ padding: 0.3 }) };
    return () => group.remove();
  }, [map]);

  useEffect(() => {
    const { group, renderer } = layer.current;
    group.clearLayers();
    for (const spot of spots) {
      const free = spot.capacity - spot.occupied;
      L.circleMarker([spot.lat, spot.lon], {
        renderer, radius: 4, color: PALETTE.ink3, weight: 1,
        fillColor: free > 0 ? PALETTE.lineTint : PALETTE.sunken, fillOpacity: 1,
      })
        .bindPopup(`<div class="map-popup"><strong>Place de stationnement</strong>`
          + `<p>${free} libre(s) sur ${spot.capacity} · ${spot.parked} vélo(s) rattaché(s)</p></div>`)
        .addTo(group);
    }
  }, [spots]);

  return null;
}

function MapLayers({ vehicles, zones, route, geofencing, selectedZoneId, onSelectZone, layers }) {
  const { zoom, spots } = useViewport(layers.parking);
  const features = useMemo(() => {
    const all = geofencing?.features ?? [];
    return {
      service: all.filter((f) => f.properties.kind === "service"),
      noRide: all.filter((f) => f.properties.kind === "no_ride"),
      slow: all.filter((f) => f.properties.kind === "slow"),
    };
  }, [geofencing]);
  const stops = route?.stops ?? [];
  const path = stops.map((s) => [s.lat, s.lon]);
  const selected = zones.find((z) => z.zone_id === selectedZoneId);
  const stationIcons = useMemo(() => stops.map((stop, index) => L.divIcon({
    className: "",
    iconSize: [28, 28],
    html: `<span class="map-station${index === 0 || index === stops.length - 1 ? " is-terminus" : ""}${
      stop.zone_id === selectedZoneId ? " is-selected" : ""}">${stop.order}</span>`,
  })), [stops, selectedZoneId]);

  return (
    <>
      {features.service.length > 0 && (
        <GeoJSON key="service" data={{ type: "FeatureCollection", features: features.service }}
                 style={zoneStyle} renderer={ZONES_RENDERER} />
      )}
      {layers.zones && features.noRide.length > 0 && (
        <GeoJSON key="no-ride" data={{ type: "FeatureCollection", features: features.noRide }}
                 style={zoneStyle} renderer={ZONES_RENDERER} />
      )}
      {layers.zones && zoom >= SLOW_ZONES_ZOOM && features.slow.length > 0 && (
        <GeoJSON key="slow" data={{ type: "FeatureCollection", features: features.slow }}
                 style={zoneStyle} renderer={ZONES_RENDERER} />
      )}

      <ParkingLayer spots={spots} />
      <VehicleLayer vehicles={vehicles} />

      {selected && (
        <Rectangle key={`sel-${selected.zone_id}`} renderer={SVG_RENDERER}
                   bounds={[[selected.lat - HALF_CELL, selected.lon - HALF_CELL],
                            [selected.lat + HALF_CELL, selected.lon + HALF_CELL]]}
                   pathOptions={{ color: PALETTE.lineText, weight: 2.5, dashArray: "4 4", fillColor: PALETTE.line,
                                  fillOpacity: 0.1, className: "zone-path is-active", interactive: false }} />
      )}

      {layers.route && path.length > 1 && (
        <>
          <Polyline positions={path} renderer={SVG_RENDERER} interactive={false}
                    pathOptions={{ color: PALETTE.card, weight: 11, lineCap: "round", lineJoin: "round" }} />
          <Polyline key={path.join()} positions={path} renderer={SVG_RENDERER} interactive={false}
                    pathOptions={{ color: PALETTE.line, weight: 6, lineCap: "round", lineJoin: "round",
                                   className: "route-path" }} />
        </>
      )}
      {layers.route && stops.map((stop, index) => (
        <Marker key={stop.zone_id} position={[stop.lat, stop.lon]} keyboard={false} icon={stationIcons[index]}
                eventHandlers={{ click: () => onSelectZone(stop) }}
                title={`Arrêt ${stop.order} · ${stop.name}`} />
      ))}
    </>
  );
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

  const pct = Math.max(0, Math.min(100, vehicle.battery_pct ?? 0));
  return (
    <div className="map-popup vehicle-popup">
      <div className="popup-head">
        <span className={`shape shape-${vehicle.battery_level}`} aria-hidden="true" />
        <strong>{formatNumber(vehicle.battery_pct, " %")} · {LEVEL_LABELS[vehicle.battery_level]}</strong>
      </div>
      <div className="gauge" aria-hidden="true">
        <span style={{ width: `${pct}%`, background: LEVEL_COLORS[vehicle.battery_level] }} />
      </div>
      <dl>
        <dt>Autonomie</dt><dd>{formatNumber(vehicle.range_km, " km")}</dd>
        <dt>Statut</dt><dd>{STATUS_LABELS[vehicle.status]}</dd>
        <dt>Stationnement</dt><dd>{vehicle.spot_id ? "sur une place" : "hors place (> 25 m)"}</dd>
        <dt>Remontée</dt><dd>{formatAge(vehicle.last_reported)}{vehicle.is_stale ? " (périmée)" : ""}</dd>
        <dt>Identifiant</dt><dd className="mono">{vehicle.vehicle_id.slice(0, 13)}…</dd>
      </dl>
      <p className="popup-sub">Batterie sur 24 h (Cassandra)</p>
      {history.points === null && <p className="popup-sub">Chargement…</p>}
      {history.error && <p className="popup-sub">Historique indisponible</p>}
      {history.points?.length > 1 && (
        <div style={{ width: 228, height: 64 }}>
          <ResponsiveContainer>
            <LineChart data={history.points}>
              <YAxis domain={[0, 100]} hide />
              <Tooltip labelFormatter={(_, p) => formatTime(p?.[0]?.payload?.captured_at)}
                       formatter={(v) => [`${v} %`, "Batterie"]} />
              <Line type="monotone" dataKey="battery_pct" stroke={PALETTE.line} dot={false}
                    strokeWidth={2} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
      {history.points?.length === 1 && (
        <p className="popup-sub">Un seul point : l'identifiant change après chaque trajet.</p>
      )}
    </div>
  );
}

function ZoomControls() {
  const map = useMap();
  return (
    <div className="map-zoom">
      <button type="button" onClick={() => map.zoomIn()} aria-label="Zoomer"><Plus size={16} /></button>
      <button type="button" onClick={() => map.zoomOut()} aria-label="Dézoomer"><Minus size={16} /></button>
    </div>
  );
}

const LAYER_LABELS = { route: "Tournée", zones: "Zones réglementées", parking: "Places (zoom ≥ 16)" };

function FleetMap({ vehicles, zones, route, geofencing, focus, selectedZoneId, onSelectZone }) {
  const [layers, setLayers] = useState({ route: true, zones: true, parking: true });
  const bounds = geofencing?.bounds ?? FALLBACK_BOUNDS;

  return (
    <section className="panel map-panel" id="carte" aria-label="Carte des véhicules">
      <MapContainer center={PARIS} zoom={INITIAL_ZOOM} preferCanvas className="map" zoomControl={false}
                    minZoom={MIN_ZOOM} maxZoom={MAX_ZOOM} maxBounds={paddedBounds(bounds)}
                    maxBoundsViscosity={1} scrollWheelZoom={false} attributionControl>
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          minZoom={MIN_ZOOM}
          maxZoom={MAX_ZOOM}
        />
        <MapLayers vehicles={vehicles} zones={zones} route={route} geofencing={geofencing}
                   selectedZoneId={selectedZoneId} onSelectZone={onSelectZone} layers={layers} />
        <ZoomControls />
        <FlyTo target={focus} />
      </MapContainer>

      <fieldset className="map-layers">
        <legend><Layers size={15} aria-hidden="true" />Calques</legend>
        {Object.entries(LAYER_LABELS).map(([key, label]) => (
          <label key={key}>
            <input type="checkbox" checked={layers[key]}
                   onChange={() => setLayers((current) => ({ ...current, [key]: !current[key] }))} />
            {label}
          </label>
        ))}
      </fieldset>

      <ul className="map-legend" aria-label="Légende">
        {["critical", "low", "ok"].map((level) => (
          <li key={level}><span className={`shape shape-${level}`} />{LEVEL_LABELS[level]}
            <small>{level === "critical" ? "< 20 %" : level === "low" ? "20–40 %" : "≥ 40 %"}</small></li>
        ))}
        <li><span className="legend-line" />Tournée</li>
        <li><span className="legend-noride" />Zone interdite</li>
      </ul>
    </section>
  );
}

// La page se re-rend au défilement (section active) : la carte, elle, seulement si ses données changent
export default memo(FleetMap);
