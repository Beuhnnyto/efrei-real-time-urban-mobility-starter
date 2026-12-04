import { CloudRain, RefreshCw, Thermometer, Wind } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { formatAge, formatNumber, formatTime, freshness } from "../lib/format.js";
import { useScrollSpy } from "../lib/useScrollSpy.js";
import Brand from "./Brand.jsx";

const FRESHNESS_LABEL = { fresh: "Données fraîches", late: "Collecte en retard", stale: "Données périmées" };

export const SECTIONS = [
  { id: "tournee", label: "Tournée", count: (d) => d?.overview?.route?.stops?.length, unit: "arrêts" },
  { id: "carte", label: "Carte & indicateurs", count: (d) => d?.vehicles?.count, unit: "véhicules" },
  { id: "historique", label: "Historique", count: (d) => d?.timeseries?.length, unit: "collectes" },
  { id: "donnees", label: "Données" },
];

const SECTION_IDS = SECTIONS.map((s) => s.id);

export default function Header({ data, activeSection: forcedSection, autoRefresh, onToggleAuto, onRefresh, loading }) {
  // Le suivi de section vit ici : au défilement, seul l'en-tête se re-rend, pas la carte ni les graphiques
  const spied = useScrollSpy(SECTION_IDS, { ready: Boolean(data) });
  const activeSection = forcedSection ?? spied;
  const ingestion = data?.ingestion;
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
      <div className="header-row">
        <Brand />
        <nav className="sections" aria-label="Sections">
          {SECTIONS.map((section) => {
            const count = section.count?.(data);
            return (
              <a key={section.id} href={`#${section.id}`}
                 className={activeSection === section.id ? "is-active" : ""}
                 aria-current={activeSection === section.id ? "location" : undefined}>
                {section.label}
                {Number.isFinite(count) && (
                  <span className="count" title={`${formatNumber(count)} ${section.unit}`}>{formatNumber(count)}</span>
                )}
              </a>
            );
          })}
        </nav>
        <div className="header-meta">
          {weather && (
            <span className="chip chip-weather" title="Météo à l'heure de la dernière collecte (Open-Meteo)">
              <Thermometer size={15} aria-hidden="true" />{formatNumber(weather.temperature_c, " °C")}
              <CloudRain size={15} aria-hidden="true" />{formatNumber(weather.precipitation_mm, " mm")}
              <Wind size={15} aria-hidden="true" />{formatNumber(weather.wind_kmh, " km/h")}
            </span>
          )}
          {ingestion === undefined ? (
            // Premier chargement : on ne sait pas encore, ce n'est pas « jamais »
            <span className="chip chip-freshness">
              <span className="dot" aria-hidden="true" />Recherche de la dernière collecte…
            </span>
          ) : (
            <span className={`chip chip-freshness freshness-${state}`} title={FRESHNESS_LABEL[state]}>
              <span key={pulse} className={`dot ${pulse ? "dot-pulse" : ""}`} aria-hidden="true" />
              Collecte {formatTime(finishedAt)} · {formatAge(finishedAt)}
            </span>
          )}
          <label className="toggle">
            <input type="checkbox" checked={autoRefresh} onChange={onToggleAuto} />
            Auto (60 s)
          </label>
          <button type="button" className={`btn btn-refresh ${loading ? "is-loading" : ""}`}
                  onClick={onRefresh} disabled={loading}>
            <RefreshCw size={15} aria-hidden="true" className="refresh-icon" />
            {loading ? "Chargement…" : "Actualiser"}
          </button>
        </div>
      </div>
    </header>
  );
}
