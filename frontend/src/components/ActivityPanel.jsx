import { ArrowDownLeft, ArrowUpRight, SquareParking } from "lucide-react";
import { LEVEL_LABELS, formatNumber } from "../lib/format.js";

/** Activité entre deux collectes et stationnement : indicateurs de flotte (non filtrés). */
export default function ActivityPanel({ activity, parking, distribution }) {
  const levels = ["critical", "low", "ok"].map((level) => ({
    level,
    count: distribution.filter((b) => b.level === level).reduce((sum, b) => sum + b.count, 0),
  }));
  const total = levels.reduce((sum, l) => sum + l.count, 0);

  return (
    <section className="panel activity" aria-label="Activité et stationnement">
      <div className="activity-grid">
        <div className="stat">
          <span className="stat-label"><ArrowUpRight size={15} aria-hidden="true" />Départs</span>
          <strong>{activity ? formatNumber(activity.departed) : "—"}</strong>
          <span className="stat-hint">
            {activity ? `en ${formatNumber(activity.interval_min)} min · locations ou ramassages estimés`
              : "après deux collectes rapprochées"}
          </span>
        </div>
        <div className="stat">
          <span className="stat-label"><ArrowDownLeft size={15} aria-hidden="true" />Arrivées</span>
          <strong>{activity ? formatNumber(activity.arrived) : "—"}</strong>
          <span className="stat-hint">retours ou dépôts estimés</span>
        </div>
        <div className="stat">
          <span className="stat-label"><SquareParking size={15} aria-hidden="true" />Places libres</span>
          <strong>{parking ? formatNumber(parking.free) : "—"}</strong>
          <span className="stat-hint">
            {parking ? `sur ${formatNumber(parking.capacity)} · ${formatNumber(parking.spots)} places`
              : "places non collectées"}
          </span>
        </div>
      </div>

      <div className="split" aria-label="Répartition des niveaux de batterie">
        <div className="split-head">
          <span>Répartition batterie</span>
          <span>{formatNumber(total)} véhicules</span>
        </div>
        <div className="split-bar">
          {levels.map((l) => (
            <span key={l.level} className={`seg-${l.level}`}
                  style={{ flexGrow: total ? l.count : 1 }} title={`${LEVEL_LABELS[l.level]} : ${l.count}`} />
          ))}
        </div>
        <ul className="split-legend">
          {levels.map((l) => (
            <li key={l.level}>
              <span className={`shape shape-${l.level}`} aria-hidden="true" />
              <b>{formatNumber(l.count)}</b> {LEVEL_LABELS[l.level].toLowerCase()}s
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
