import { CRITICAL_BELOW } from "../lib/format.js";
import { DEFAULT_FILTERS } from "../lib/api.js";

const AVAILABILITY = [
  ["all", "Tous"],
  ["available", "Disponibles"],
  ["unavailable", "Indisponibles"],
];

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
  const availabilityIndex = Math.max(0, AVAILABILITY.findIndex(([v]) => v === filters.availability));

  return (
    <section className="filters" aria-label="Filtres">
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
        Batterie &lt; 20 %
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

      {/* L'indicateur glisse vers l'option choisie (--index) : le changement d'état se lit */}
      <div className="segmented" role="radiogroup" aria-label="Disponibilité"
           style={{ "--index": availabilityIndex, "--count": AVAILABILITY.length }}>
        {AVAILABILITY.map(([value, label]) => (
          <button key={value} type="button" role="radio" aria-checked={filters.availability === value}
                  className={filters.availability === value ? "is-active" : ""}
                  onClick={() => onChange({ ...filters, availability: value })}>
            {label}
          </button>
        ))}
      </div>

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

      <button type="button" className="btn btn-ghost" onClick={() => onChange(DEFAULT_FILTERS)}>
        Réinitialiser
      </button>
    </section>
  );
}
