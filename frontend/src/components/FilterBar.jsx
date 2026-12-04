import { BatteryLow, RotateCcw, SlidersHorizontal } from "lucide-react";
import { useState } from "react";
import { CRITICAL_BELOW } from "../lib/format.js";
import { DEFAULT_FILTERS } from "../lib/api.js";

const PERIODS = [
  ["1h", "1 h"],
  ["6h", "6 h"],
  ["24h", "24 h"],
  ["7d", "7 j"],
];

export default function FilterBar({ filters, vehicleTypes, onChange }) {
  const set = (key) => (event) => {
    const raw = event.target.value;
    onChange({ ...filters, [key]: event.target.type === "range" ? Number(raw) : raw });
  };
  const criticalOnly = filters.batteryMin === 0 && filters.batteryMax === CRITICAL_BELOW;
  // Sur mobile, les filtres détaillés se replient : la tournée reste dans le premier écran
  const [expanded, setExpanded] = useState(false);

  return (
    <section className={`filters ${expanded ? "is-expanded" : ""}`} aria-label="Filtres">
      <button
        type="button"
        className={`btn btn-critical ${criticalOnly ? "is-active" : ""}`}
        aria-pressed={criticalOnly}
        onClick={() =>
          onChange({
            ...filters,
            batteryMin: 0,
            batteryMax: criticalOnly ? 100 : CRITICAL_BELOW,
          })
        }
      >
        <BatteryLow size={16} aria-hidden="true" />
        Batterie &lt; 20 %
      </button>
      <button type="button" className="btn btn-ghost filters-toggle" aria-expanded={expanded}
              onClick={() => setExpanded((v) => !v)}>
        <SlidersHorizontal size={15} aria-hidden="true" />
        {expanded ? "Masquer les filtres" : "Plus de filtres"}
      </button>

      <div className="filter-ranges">
        <label className="field">
          <span>Batterie min : {filters.batteryMin} %</span>
          <input type="range" min="0" max="100" step="5" value={filters.batteryMin}
                 onChange={set("batteryMin")} aria-label="Batterie minimum" />
        </label>
        <label className="field">
          <span>Batterie max : {filters.batteryMax} %</span>
          <input type="range" min="0" max="100" step="5" value={filters.batteryMax}
                 onChange={set("batteryMax")} aria-label="Batterie maximum" />
        </label>
        <label className="field">
          <span>Autonomie min : {filters.rangeMinKm} km</span>
          <input type="range" min="0" max="80" step="5" value={filters.rangeMinKm}
                 onChange={set("rangeMinKm")} aria-label="Autonomie minimum" />
        </label>
      </div>

      <label className="field" title="Dott ne publie que les vélos louables : « indisponibles » est vide par construction">
        <span>Disponibilité</span>
        <select value={filters.availability} onChange={set("availability")} aria-label="Disponibilité">
          <option value="all">Toutes</option>
          <option value="available">Disponibles (estimées)</option>
          <option value="unavailable">Indisponibles · non publiés</option>
        </select>
      </label>

      <label className="field">
        <span>Type</span>
        <select value={filters.vehicleType} onChange={set("vehicleType")} aria-label="Type de véhicule">
          <option value="">Tous les types</option>
          {vehicleTypes.map((t) => (
            <option key={t.vehicle_type} value={t.vehicle_type}>
              {t.vehicle_type} ({t.vehicles})
            </option>
          ))}
        </select>
      </label>

      <label className="field">
        <span>Période historique</span>
        <select value={filters.period} onChange={set("period")} aria-label="Période">
          {PERIODS.map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
      </label>

      <button type="button" className="btn btn-ghost btn-reset" onClick={() => onChange(DEFAULT_FILTERS)}
              title="Réinitialiser les filtres">
        <RotateCcw size={15} aria-hidden="true" />
        <span className="btn-reset-label">Réinitialiser</span>
      </button>
    </section>
  );
}
