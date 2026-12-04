import { formatNumber } from "../lib/format.js";

/** Cellules de ~550 m où une tournée de recharge traite le plus de véhicules faibles. */
export default function ZonesPanel({ zones, selectedId, onSelect }) {
  const maxScore = Math.max(1, ...zones.map((z) => z.score));
  return (
    <section className="panel zones" aria-labelledby="zones-title">
      <h2 id="zones-title">Tournée de recharge suggérée</h2>
      <p className="panel-sub">Score = critiques + ½ faibles, par cellule de ~550 m</p>
      {zones.length === 0 ? (
        <p className="empty">Aucune zone prioritaire sur la sélection.</p>
      ) : (
        <ol>
          {zones.map((zone, index) => (
            <li key={zone.zone_id}>
              <button type="button" onClick={() => onSelect(zone)}
                      className={zone.zone_id === selectedId ? "is-selected" : ""}
                      aria-current={zone.zone_id === selectedId ? "true" : undefined}
                      aria-label={`Centrer la carte sur la zone ${index + 1}`}>
                <span className="zone-rank">{index + 1}</span>
                <span className="zone-body">
                  {/* scaleX plutôt que width : la barre suit le score sans recalcul de mise en page */}
                  <span className="zone-track" aria-hidden="true">
                    <span className="zone-bar" style={{ "--fill": zone.score / maxScore }} />
                  </span>
                  <span className="zone-text">
                    {formatNumber(zone.critical)} critiques · {formatNumber(zone.low)} faibles
                    <small> / {formatNumber(zone.vehicles)} véhicules</small>
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
