import { PALETTE } from "../theme.js";

// Seuils identiques aux règles métier du backend (voltaire/etl/rules.py)
export const CRITICAL_BELOW = 20;
export const LOW_BELOW = 40;

export const LEVEL_COLORS = {
  critical: PALETTE.critical,
  low: PALETTE.low,
  ok: PALETTE.ok,
  unknown: PALETTE.neutral,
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

const NICE_STEPS = [1, 2, 2.5, 5, 10];

/** Pas « rond » (1, 2, 2,5 ou 5 × 10ⁿ) supérieur ou égal à `raw`. */
export function niceStep(raw) {
  if (!(raw > 0)) return 1;
  const magnitude = 10 ** Math.floor(Math.log10(raw));
  return NICE_STEPS.find((n) => n * magnitude >= raw - 1e-9) * magnitude;
}

/**
 * Domaine d'axe Y honnête : jamais plus serré que `minSpan`, pour qu'une variation
 * de 0,1 point ne remplisse pas tout le graphique. Aligné sur 4 pas ronds (5
 * graduations lisibles) et bornable (ex. [0, 100] pour un pourcentage).
 */
export function paddedDomain(values, minSpan, [floor, ceil] = [-Infinity, Infinity], ticks = 4) {
  const numbers = values.filter((v) => Number.isFinite(v));
  if (numbers.length === 0) return ["auto", "auto"];
  const lo = Math.min(...numbers);
  const hi = Math.max(...numbers);
  const span = Math.max(hi - lo, minSpan) * 1.2;
  const step = niceStep(span / ticks);
  let start = Math.floor(((lo + hi) / 2 - span / 2) / step) * step;
  if (start + ticks * step < hi) start += step;
  start = Math.max(floor, start);
  return [start, Math.min(ceil, start + ticks * step)];
}

export function formatDelta(delta, decimals = 0) {
  const rounded = Number(delta.toFixed(decimals));
  if (rounded === 0) return null;
  const sign = rounded > 0 ? "+" : "−";
  return `${sign}${numberFormat.format(Math.abs(rounded))}`;
}
