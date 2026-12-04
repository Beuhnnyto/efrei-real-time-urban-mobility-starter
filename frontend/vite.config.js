import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// En développement, /api est redirigé vers l'API locale (docker compose : port 8000)
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.API_UPSTREAM ?? "http://localhost:8000" },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/setupTests.js"],
    coverage: {
      provider: "v8",
      reporter: ["text", "lcov"],
      include: ["src/**/*.{js,jsx}"],
      // Exclusions justifiées dans docs/qualite.md : rendu canvas/SVG dépendant de la
      // mise en page réelle (Leaflet, Recharts) non mesurable dans jsdom.
      exclude: ["src/main.jsx", "src/setupTests.js", "src/components/FleetMap.jsx",
                "src/components/Charts.jsx", "src/**/*.test.{js,jsx}"],
    },
  },
});
