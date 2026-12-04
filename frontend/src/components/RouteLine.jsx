import { Route } from "lucide-react";
import { formatNumber } from "../lib/format.js";

export function formatDuration(minutes) {
  if (!Number.isFinite(minutes) || minutes <= 0) return "—";
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  return h ? `${h} h ${String(m).padStart(2, "0")}` : `${m} min`;
}

/**
 * La tournée de recharge dessinée comme une ligne de métro : une station par zone
 * prioritaire, dans l'ordre de passage calculé par l'API (plus proche voisin + 2-opt).
 */
export default function RouteLine({ route, selectedZoneId, onSelect }) {
  const stops = route?.stops ?? [];
  // La clé change avec le tracé : la ligne se redessine quand la tournée change
  const signature = stops.map((s) => s.zone_id).join("|");

  return (
    <section className="panel route" id="tournee" aria-labelledby="route-title">
      <div className="route-head">
        <span className="line-badge" aria-hidden="true">T1</span>
        <h2 id="route-title">Tournée de recharge suggérée</h2>
        {stops.length > 0 && (
          <p className="route-summary">
            <b>{stops.length}</b> arrêts · <b>{formatNumber(route.critical)}</b> critiques ·{" "}
            <b>{formatNumber(route.distance_km, " km")}</b> · env. <b>{formatDuration(route.duration_min)}</b>
          </p>
        )}
        <p className="route-method">
          <Route size={15} aria-hidden="true" />
          Ordre optimisé depuis la zone la plus prioritaire
        </p>
      </div>

      {stops.length === 0 ? (
        <p className="empty">Aucune zone prioritaire avec ces filtres : élargissez la plage de batterie.</p>
      ) : (
        <ol className="line" key={signature} style={{ "--stops": stops.length }}>
          {stops.map((stop, index) => {
            const terminus = index === 0 || index === stops.length - 1;
            const selected = stop.zone_id === selectedZoneId;
            return (
              <li key={stop.zone_id} style={{ "--i": index }}>
                <button type="button" onClick={() => onSelect(stop)}
                        className={`station ${terminus ? "is-terminus" : ""} ${selected ? "is-selected" : ""}`}
                        aria-current={selected ? "true" : undefined}
                        aria-label={`Arrêt ${stop.order}, ${stop.name} : ${stop.critical} critiques, ${stop.low} faibles. Centrer la carte`}>
                  <span className="station-dot">{stop.order}</span>
                  <span className="station-name">{stop.name}</span>
                  <span className="station-meta">
                    <span className="crit">{stop.critical} crit.</span>
                    {stop.leg_km > 0 && <span className="leg">+{formatNumber(stop.leg_km, " km")}</span>}
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
