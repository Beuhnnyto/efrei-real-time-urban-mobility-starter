// Source unique de la palette : exposée en variables CSS (styles.css) et utilisée
// telle quelle par Recharts/Leaflet, qui ont besoin de valeurs et non de var().
export const PALETTE = {
  bg: "#0b1119",
  panel: "#111925",
  panel2: "#172131",
  line: "#243044",
  text: "#e7ecf3",
  muted: "#97a2b4",
  accent: "#e8ff5a",
  accentInk: "#11160a",
  critical: "#ff5a4f",
  low: "#ffa53a",
  ok: "#3ddc84",
  info: "#5aa9ff",
  neutral: "#8a94a6",
};

const CSS_NAMES = {
  bg: "--bg",
  panel: "--panel",
  panel2: "--panel-2",
  line: "--line",
  text: "--text",
  muted: "--muted",
  accent: "--accent",
  accentInk: "--accent-ink",
  critical: "--critical",
  low: "--low",
  ok: "--ok",
  info: "--info",
  neutral: "--neutral",
};

export function applyTheme(root = document.documentElement) {
  for (const [key, cssName] of Object.entries(CSS_NAMES)) {
    root.style.setProperty(cssName, PALETTE[key]);
  }
}
