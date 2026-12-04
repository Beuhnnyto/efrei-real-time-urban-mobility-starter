import { useEffect, useRef, useState } from "react";
import { formatDelta, formatNumber } from "../lib/format.js";
import { useAnimatedNumber, usePrefersReducedMotion } from "../lib/motion.js";

export const DELTA_VISIBLE_MS = 8000;

/**
 * `worseWhen` indique le sens défavorable d'une variation entre deux collectes :
 * plus de vélos critiques est une mauvaise nouvelle, plus de vélos disponibles une bonne.
 */
export function kpiCards(kpis) {
  return [
    { key: "total", label: "Véhicules", value: kpis.total },
    {
      key: "available",
      label: "Disponibles (estimés)",
      value: kpis.available,
      worseWhen: "down",
      hint: `${formatNumber(kpis.availability_rate, " %")} de la sélection`,
    },
    { key: "avg_battery", label: "Batterie moyenne", value: kpis.avg_battery_pct, suffix: " %", decimals: 1, worseWhen: "down" },
    { key: "critical", label: "Critiques (< 20 %)", value: kpis.critical, tone: "critical", worseWhen: "up" },
    { key: "avg_range", label: "Autonomie moyenne", value: kpis.avg_range_km, suffix: " km", decimals: 1, worseWhen: "down" },
    { key: "disabled", label: "Désactivés", value: kpis.disabled, worseWhen: "up" },
    { key: "reserved", label: "Réservés", value: kpis.reserved },
    { key: "stale", label: "Remontées périmées", value: kpis.stale, worseWhen: "up", hint: "position/batterie > 90 min" },
  ];
}

function deltaTone(delta, worseWhen) {
  if (!worseWhen) return "neutral";
  const worse = worseWhen === "up" ? delta > 0 : delta < 0;
  return worse ? "worse" : "better";
}

function KpiCard({ card, revision, scope, reduced }) {
  const shown = useAnimatedNumber(card.value, { decimals: card.decimals ?? 0, reduced });
  const last = useRef({ value: card.value, revision, scope });
  const [delta, setDelta] = useState(null);

  useEffect(() => {
    const before = last.current;
    last.current = { value: card.value, revision, scope };
    // Écart affiché seulement pour une NOUVELLE collecte à filtres constants
    if (before.revision && revision !== before.revision && scope === before.scope
        && Number.isFinite(before.value) && Number.isFinite(card.value)) {
      const text = formatDelta(card.value - before.value, card.decimals ?? 0);
      if (text) setDelta({ text, tone: deltaTone(card.value - before.value, card.worseWhen), id: revision });
    }
  }, [card.value, card.decimals, card.worseWhen, revision, scope]);

  useEffect(() => {
    if (!delta) return undefined;
    const timer = setTimeout(() => setDelta(null), DELTA_VISIBLE_MS);
    return () => clearTimeout(timer);
  }, [delta]);

  return (
    <article className={`kpi ${card.tone ? `kpi-${card.tone}` : ""}`}>
      <span className="kpi-label">{card.label}</span>
      <strong className="kpi-value">
        {formatNumber(shown, card.suffix ?? "")}
        {delta && (
          <span key={delta.id} className={`kpi-delta kpi-delta-${delta.tone}`}
                aria-label={`${delta.text} depuis la collecte précédente`}>
            {delta.text}
          </span>
        )}
      </strong>
      {card.hint && <span className="kpi-hint">{card.hint}</span>}
    </article>
  );
}

export default function KpiGrid({ kpis, revision = null, scope = "" }) {
  const reduced = usePrefersReducedMotion();
  return (
    <section className="kpis" aria-label="Indicateurs clés">
      {kpiCards(kpis).map((card) => (
        <KpiCard key={card.key} card={card} revision={revision} scope={scope} reduced={reduced} />
      ))}
    </section>
  );
}
