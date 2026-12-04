import { formatNumber } from "../lib/format.js";

export function kpiCards(kpis) {
  return [
    { key: "total", label: "Véhicules", value: formatNumber(kpis.total) },
    {
      key: "available",
      label: "Disponibles (estimés)",
      value: formatNumber(kpis.available),
      hint: `${formatNumber(kpis.availability_rate, " %")} de la sélection`,
    },
    { key: "avg_battery", label: "Batterie moyenne", value: formatNumber(kpis.avg_battery_pct, " %") },
    { key: "critical", label: "Critiques (< 20 %)", value: formatNumber(kpis.critical), tone: "critical" },
    { key: "avg_range", label: "Autonomie moyenne", value: formatNumber(kpis.avg_range_km, " km") },
    { key: "disabled", label: "Désactivés", value: formatNumber(kpis.disabled) },
    { key: "reserved", label: "Réservés", value: formatNumber(kpis.reserved) },
    {
      key: "stale",
      label: "Remontées périmées",
      value: formatNumber(kpis.stale),
      hint: "position/batterie > 90 min",
    },
  ];
}

export default function KpiGrid({ kpis }) {
  return (
    <section className="kpis" aria-label="Indicateurs clés">
      {kpiCards(kpis).map((card) => (
        <article key={card.key} className={`kpi ${card.tone ? `kpi-${card.tone}` : ""}`}>
          <span className="kpi-label">{card.label}</span>
          <strong className="kpi-value">{card.value}</strong>
          {card.hint && <span className="kpi-hint">{card.hint}</span>}
        </article>
      ))}
    </section>
  );
}
