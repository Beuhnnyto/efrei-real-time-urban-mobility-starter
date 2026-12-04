import { formatAge, formatTime, freshness } from "../lib/format.js";

const FRESHNESS_LABEL = { fresh: "Données fraîches", late: "Collecte en retard", stale: "Données périmées" };

export default function Header({ ingestion, autoRefresh, onToggleAuto, onRefresh, loading }) {
  const finishedAt = ingestion?.finished_at;
  const state = freshness(finishedAt);
  const weather = ingestion?.weather;

  return (
    <header className="header">
      <div className="brand">
        <svg viewBox="0 0 32 32" aria-hidden="true" className="brand-mark">
          <path d="M18 4 8 18h7l-2 10 11-15h-7z" />
        </svg>
        <div>
          <h1>Voltaire</h1>
          <p>Supervision de la flotte Dott · Paris</p>
        </div>
      </div>

      <div className="header-meta">
        {weather && (
          <span className="chip" title="Météo à l'heure de la dernière collecte (Open-Meteo)">
            {weather.temperature_c ?? "—"} °C · {weather.precipitation_mm ?? "—"} mm ·{" "}
            {weather.wind_kmh ?? "—"} km/h
          </span>
        )}
        <span className={`chip freshness-${state}`} title={FRESHNESS_LABEL[state]}>
          <span className="dot" aria-hidden="true" />
          Dernière ingestion : {formatTime(finishedAt)} ({formatAge(finishedAt)})
        </span>
        <label className="toggle">
          <input type="checkbox" checked={autoRefresh} onChange={onToggleAuto} />
          Auto (60 s)
        </label>
        <button type="button" className="btn" onClick={onRefresh} disabled={loading}>
          {loading ? "Chargement…" : "Actualiser"}
        </button>
      </div>
    </header>
  );
}
