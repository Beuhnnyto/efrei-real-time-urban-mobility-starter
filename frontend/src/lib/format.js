// Seuils identiques aux règles métier du backend (voltaire/etl/rules.py)
export const CRITICAL_BELOW = 20;
export const LOW_BELOW = 40;

export const LEVEL_COLORS = {
  critical: "#ff5a4f",
  low: "#ffa53a",
  ok: "#3ddc84",
  unknown: "#8a94a6",
};

export const LEVEL_LABELS = {
  critical: "Critique",
  low: "Faible",
  ok: "Correct",
  unknown: "Inconnue",
};

export const STATUS_LABELS = {
  available: "Disponible",
  reserved: "Réservé",
  disabled: "Désactivé",
};

export function batteryLevel(pct) {
  if (pct === null || pct === undefined || Number.isNaN(pct)) return "unknown";
  if (pct < CRITICAL_BELOW) return "critical";
  if (pct < LOW_BELOW) return "low";
  return "ok";
}

export function batteryColor(pct) {
  return LEVEL_COLORS[batteryLevel(pct)];
}

const numberFormat = new Intl.NumberFormat("fr-FR");

export function formatNumber(value, suffix = "") {
  if (value === null || value === undefined) return "—";
  return `${numberFormat.format(value)}${suffix}`;
}

export function formatTime(iso) {
  if (!iso) return "—";
  return new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}

export function formatAge(iso, now = Date.now()) {
  if (!iso) return "jamais";
  const seconds = Math.max(0, Math.round((now - new Date(iso).getTime()) / 1000));
  if (seconds < 60) return `il y a ${seconds} s`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `il y a ${minutes} min`;
  return `il y a ${Math.round(minutes / 60)} h`;
}

/** Fraîcheur de la donnée : au-delà de 2 ttl (10 min) sans collecte, on alerte. */
export function freshness(iso, now = Date.now()) {
  if (!iso) return "stale";
  const minutes = (now - new Date(iso).getTime()) / 60000;
  if (minutes <= 10) return "fresh";
  if (minutes <= 30) return "late";
  return "stale";
}
