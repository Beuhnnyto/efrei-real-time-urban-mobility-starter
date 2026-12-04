import { useEffect, useRef, useState } from "react";
import { formatAge, formatTime, freshness } from "../lib/format.js";

const FRESHNESS_LABEL = { fresh: "Données fraîches", late: "Collecte en retard", stale: "Données périmées" };

function RefreshIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true" className="refresh-icon">
      <path d="M16.5 10a6.5 6.5 0 1 1-1.9-4.6" fill="none" stroke="currentColor" strokeWidth="1.8"
            strokeLinecap="round" />
      <path d="M15.2 2.6v3.5h-3.5" fill="none" stroke="currentColor" strokeWidth="1.8"
            strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export default function Header({ ingestion, autoRefresh, onToggleAuto, onRefresh, loading }) {
  const finishedAt = ingestion?.finished_at;
  const state = freshness(finishedAt);
  const weather = ingestion?.weather;

  // Une nouvelle collecte arrive : le témoin de fraîcheur émet une onde (une seule fois)
  const previous = useRef(finishedAt);
  const [pulse, setPulse] = useState(0);
  useEffect(() => {
    if (previous.current && finishedAt && finishedAt !== previous.current) setPulse((n) => n + 1);
    previous.current = finishedAt;
  }, [finishedAt]);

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
        {ingestion === undefined ? (
          // Premier chargement : on ne sait pas encore, ce n'est pas « jamais »
          <span className="chip chip-freshness">
            <span className="dot" aria-hidden="true" />
            Recherche de la dernière collecte…
          </span>
        ) : (
          <span className={`chip chip-freshness freshness-${state}`} title={FRESHNESS_LABEL[state]}>
            <span key={pulse} className={`dot ${pulse ? "dot-pulse" : ""}`} aria-hidden="true" />
            Dernière ingestion : {formatTime(finishedAt)} ({formatAge(finishedAt)})
          </span>
        )}
        <label className="toggle">
          <input type="checkbox" checked={autoRefresh} onChange={onToggleAuto} />
          Auto (60 s)
        </label>
        <button type="button" className={`btn btn-refresh ${loading ? "is-loading" : ""}`}
                onClick={onRefresh} disabled={loading}>
          <RefreshIcon />
          {loading ? "Chargement…" : "Actualiser"}
        </button>
      </div>
    </header>
  );
}
