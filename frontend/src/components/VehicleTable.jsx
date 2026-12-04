import {
  LEVEL_COLORS,
  LEVEL_LABELS,
  STATUS_LABELS,
  formatAge,
  formatNumber,
} from "../lib/format.js";

const MAX_ROWS = 200;

export default function VehicleTable({ vehicles, total, onSelect, onReset }) {
  const rows = vehicles.slice(0, MAX_ROWS);
  return (
    <section className="panel table-panel" aria-labelledby="table-title">
      <h2 id="table-title">Véhicules de la sélection</h2>
      <p className="panel-sub">
        Triés par batterie croissante · {formatNumber(Math.min(rows.length, total))} affichés sur{" "}
        {formatNumber(total)} · Entrée ou clic : centrer la carte
      </p>
      {rows.length === 0 ? (
        <div className="empty-state">
          <p>Aucun véhicule ne correspond à ces filtres.</p>
          <button type="button" className="btn" onClick={onReset}>Réinitialiser les filtres</button>
        </div>
      ) : (
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                <th scope="col">Batterie</th>
                <th scope="col">Autonomie</th>
                <th scope="col">Statut</th>
                <th scope="col">Remontée</th>
                <th scope="col">Identifiant</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((v) => (
                <tr key={v.vehicle_id} onClick={() => onSelect(v)} tabIndex={0}
                    onKeyDown={(e) => e.key === "Enter" && onSelect(v)}>
                  <td>
                    <span className="level-pill" style={{ "--level": LEVEL_COLORS[v.battery_level] }}>
                      {formatNumber(v.battery_pct, " %")} · {LEVEL_LABELS[v.battery_level]}
                    </span>
                  </td>
                  <td>{formatNumber(v.range_km, " km")}</td>
                  <td>{STATUS_LABELS[v.status] ?? v.status}</td>
                  <td>{formatAge(v.last_reported)}</td>
                  <td className="mono">{v.vehicle_id.slice(0, 8)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
