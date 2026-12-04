// Source unique de la palette « plan de ligne » : exposée en variables CSS (styles.css)
// et utilisée telle quelle par Recharts/Leaflet, qui ont besoin de valeurs, pas de var().
// Chaque couleur d'état a une variante « texte » qui tient 4,5:1 sur fond blanc.
export const PALETTE = {
  ground: "#f7f8fa",
  card: "#ffffff",
  sunken: "#eef1f5",
  rule: "#e3e6ec",
  ruleStrong: "#c9ced8",
  ink: "#16213e",
  ink2: "#4a5572",
  ink3: "#5d6880",
  line: "#00a88f", // la ligne de la tournée, la marque, la sélection
  lineText: "#007a67",
  lineTint: "#e6f6f3",
  critical: "#d7372f",
  criticalText: "#c22e26",
  criticalTint: "#fdeceb",
  low: "#e8901c",
  lowText: "#9a5800",
  lowTint: "#fdf3e4",
  ok: "#1f9d55",
  okText: "#157a3b",
  okTint: "#e8f5ee",
  info: "#2f6fd6",
  neutral: "#8a93a6",
  water: "#bcd6ea",
};

const toCss = (key) => `--${key.replace(/[A-Z]/g, (c) => `-${c.toLowerCase()}`)}`;

export function applyTheme(root = document.documentElement) {
  for (const [key, value] of Object.entries(PALETTE)) {
    root.style.setProperty(toCss(key), value);
  }
}
