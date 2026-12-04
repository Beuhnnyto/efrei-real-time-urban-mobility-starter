import { Database, Euro, Info } from "lucide-react";
import { formatNumber, formatTime } from "../lib/format.js";

const REJECTION_LABELS = {
  not_an_object: "objet invalide",
  missing_id: "identifiant manquant",
  invalid_coordinates: "coordonnées invalides",
  outside_service_area: "hors zone de service",
  invalid_status: "statut illisible",
  battery_out_of_range: "batterie hors bornes",
  negative_range: "autonomie négative",
  future_timestamp: "date dans le futur",
};

export function describePricing(pricing) {
  const plan = pricing?.[0];
  if (!plan) return null;
  const rate = plan.per_min_pricing?.[0]?.rate;
  const unlock = formatNumber(plan.price, " €");
  return rate !== undefined ? `${unlock} le déverrouillage + ${formatNumber(rate, " €")}/min` : unlock;
}

/** Ce que disent — et ne disent pas — les données : sources, limites, qualité de la collecte. */
export default function DataPanel({ ingestion, pricing }) {
  const quality = ingestion?.quality;
  const rejected = Object.entries(quality?.rejected ?? {});
  const price = describePricing(pricing);

  return (
    <section className="panel data-panel" aria-labelledby="data-title">
      <h2 id="data-title"><Database size={17} aria-hidden="true" />Données et limites</h2>
      <div className="data-grid">
        <div>
          <h3>Dernière collecte</h3>
          {ingestion ? (
            <dl className="facts">
              <dt>Terminée</dt><dd>{formatTime(ingestion.finished_at)} ({ingestion.status})</dd>
              <dt>Véhicules reçus</dt><dd>{formatNumber(quality?.raw_count)}</dd>
              <dt>Retenus</dt><dd>{formatNumber(quality?.valid_count)}</dd>
              <dt>Rejetés</dt>
              <dd>
                {rejected.length === 0 ? "aucun"
                  : rejected.map(([reason, n]) => `${n} ${REJECTION_LABELS[reason] ?? reason}`).join(", ")}
              </dd>
              <dt>Doublons</dt><dd>{formatNumber(quality?.duplicates)}</dd>
            </dl>
          ) : <p className="empty">Aucune collecte réussie pour l'instant.</p>}
        </div>
        <div>
          <h3>Ce que le flux public ne dit pas</h3>
          <ul className="notes">
            <li><Info size={15} aria-hidden="true" /><span>Dott ne publie que les vélos <b>louables</b> : désactivés et
              réservés n'apparaissent jamais, d'où « non publié » plutôt qu'un faux zéro.</span></li>
            <li><Info size={15} aria-hidden="true" /><span>L'identifiant d'un vélo <b>change après chaque trajet</b> :
              les départs et arrivées entre deux collectes estiment l'activité, l'historique d'un vélo reste court.</span></li>
            <li><Info size={15} aria-hidden="true" /><span>La disponibilité est <b>estimée</b> (ni désactivé, ni réservé),
              sans garantie commerciale.</span></li>
          </ul>
        </div>
        <div>
          <h3>Sources</h3>
          <ul className="notes">
            <li>Dott GBFS 2.3 : véhicules, types, places virtuelles, zones réglementées, tarif.</li>
            <li>Open-Meteo : météo à chaque collecte.</li>
            <li>PostgreSQL (état courant) · Cassandra RF = 3 (historique).</li>
            {price && <li><Euro size={15} aria-hidden="true" /><span>Tarif publié : {price}.</span></li>}
          </ul>
        </div>
      </div>
    </section>
  );
}
