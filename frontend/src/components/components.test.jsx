import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import App from "../App.jsx";
import { DEFAULT_FILTERS } from "../lib/api.js";
import FilterBar from "./FilterBar.jsx";
import Header from "./Header.jsx";
import KpiGrid, { kpiCards } from "./KpiGrid.jsx";
import VehicleTable from "./VehicleTable.jsx";
import ZonesPanel from "./ZonesPanel.jsx";

// Leaflet et Recharts dépendent du canvas et de la mise en page réelle : remplacés ici
vi.mock("./FleetMap.jsx", () => ({
  default: ({ vehicles, focus, selectedZoneId }) => (
    <div data-testid="map">
      {vehicles.length} marqueurs{focus ? ` · focus ${focus.zoom}` : ""}{selectedZoneId ? ` · zone ${selectedZoneId}` : ""}
    </div>
  ),
}));
vi.mock("./Charts.jsx", () => ({
  DistributionCharts: () => <div data-testid="distribution" />,
  HistoryCharts: ({ error }) => <div data-testid="history">{error}</div>,
}));

const KPIS = {
  total: 4856, available: 4800, availability_rate: 98.8, avg_battery_pct: 53.5, critical: 480,
  disabled: 30, reserved: 26, avg_range_km: 39.2, stale: 3,
};

const VEHICLE = {
  vehicle_id: "e059e0ee-f779-4a55", battery_pct: 9, battery_level: "critical", range_km: 3.26,
  status: "available", last_reported: new Date().toISOString(), lat: 48.86, lon: 2.35,
};

const ZONES = [
  { zone_id: "1:1", lat: 48.86, lon: 2.35, vehicles: 63, critical: 7, low: 20, score: 17 },
  { zone_id: "2:2", lat: 48.87, lon: 2.32, vehicles: 42, critical: 8, low: 15, score: 15.5 },
];

describe("KpiGrid", () => {
  it("affiche les 8 indicateurs", () => {
    render(<KpiGrid kpis={KPIS} />);
    expect(kpiCards(KPIS)).toHaveLength(8);
    expect(screen.getByText("Critiques (< 20 %)").nextSibling).toHaveTextContent("480");
    expect(screen.getByText("98,8 % de la sélection")).toBeInTheDocument();
    expect(screen.getByText("39,2 km")).toBeInTheDocument();
  });
});

describe("Header", () => {
  it("montre la dernière ingestion, la météo et les actions", async () => {
    const onRefresh = vi.fn();
    const onToggleAuto = vi.fn();
    const ingestion = {
      finished_at: new Date(Date.now() - 2 * 60000).toISOString(),
      weather: { temperature_c: 5.6, precipitation_mm: 0, wind_kmh: 5.4 },
    };
    render(<Header ingestion={ingestion} autoRefresh onToggleAuto={onToggleAuto} onRefresh={onRefresh} loading={false} />);
    expect(screen.getByText(/il y a 2 min/)).toHaveClass("chip");
    expect(document.querySelector(".dot-pulse")).toBeNull();
    expect(screen.getByText(/5.6 °C/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Actualiser" }));
    await userEvent.click(screen.getByLabelText("Auto (60 s)"));
    expect(onRefresh).toHaveBeenCalledOnce();
    expect(onToggleAuto).toHaveBeenCalledOnce();
  });

  it("émet une onde quand une nouvelle collecte arrive", () => {
    const props = { autoRefresh: true, onToggleAuto: vi.fn(), onRefresh: vi.fn(), loading: false };
    const first = { finished_at: new Date(Date.now() - 60000).toISOString(), weather: null };
    const { rerender } = render(<Header ingestion={first} {...props} />);
    expect(document.querySelector(".dot-pulse")).toBeNull();
    rerender(<Header ingestion={{ ...first, finished_at: new Date().toISOString() }} {...props} />);
    expect(document.querySelector(".dot-pulse")).not.toBeNull();
  });

  it("reste neutre tant que la première réponse n'est pas arrivée", () => {
    render(<Header ingestion={undefined} autoRefresh onToggleAuto={vi.fn()} onRefresh={vi.fn()} loading />);
    expect(screen.getByText("Recherche de la dernière collecte…")).toBeInTheDocument();
    expect(screen.queryByText(/jamais/)).toBeNull();
  });

  it("signale l'absence d'ingestion et le chargement", () => {
    render(<Header ingestion={null} autoRefresh={false} onToggleAuto={vi.fn()} onRefresh={vi.fn()} loading />);
    expect(screen.getByText(/jamais/).closest(".chip")).toHaveClass("freshness-stale");
    expect(screen.getByRole("button", { name: "Chargement…" })).toBeDisabled();
  });
});

describe("FilterBar", () => {
  const types = [{ vehicle_type: "dott_bicycle", vehicles: 12 }];

  it("active puis désactive le raccourci batterie < 20 %", async () => {
    const onChange = vi.fn();
    const { rerender } = render(<FilterBar filters={DEFAULT_FILTERS} vehicleTypes={types} onChange={onChange} />);
    await userEvent.click(screen.getByRole("button", { name: "Batterie < 20 %" }));
    expect(onChange).toHaveBeenLastCalledWith({ ...DEFAULT_FILTERS, batteryMax: 20 });

    const critical = { ...DEFAULT_FILTERS, batteryMax: 20 };
    rerender(<FilterBar filters={critical} vehicleTypes={types} onChange={onChange} />);
    const button = screen.getByRole("button", { name: "Batterie < 20 %" });
    expect(button).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(button);
    expect(onChange).toHaveBeenLastCalledWith({ ...critical, batteryMax: 100 });
  });

  it("propage curseurs, disponibilité, type, période et réinitialisation", async () => {
    const onChange = vi.fn();
    const filters = { ...DEFAULT_FILTERS, rangeMinKm: 10 };
    render(<FilterBar filters={filters} vehicleTypes={types} onChange={onChange} />);
    fireEvent.change(screen.getByLabelText("Batterie minimum"), { target: { value: "30" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...filters, batteryMin: 30 });
    fireEvent.change(screen.getByLabelText("Autonomie minimum"), { target: { value: "15" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...filters, rangeMinKm: 15 });
    await userEvent.click(screen.getByRole("radio", { name: "Disponibles" }));
    expect(onChange).toHaveBeenLastCalledWith({ ...filters, availability: "available" });
    await userEvent.selectOptions(screen.getByLabelText("Type de véhicule"), "dott_bicycle");
    expect(onChange).toHaveBeenLastCalledWith({ ...filters, vehicleType: "dott_bicycle" });
    await userEvent.selectOptions(screen.getByLabelText("Période"), "7d");
    expect(onChange).toHaveBeenLastCalledWith({ ...filters, period: "7d" });
    await userEvent.click(screen.getByRole("button", { name: "Réinitialiser" }));
    expect(onChange).toHaveBeenLastCalledWith(DEFAULT_FILTERS);
    expect(screen.getByText("dott_bicycle (12)")).toBeInTheDocument();
  });
});

describe("ZonesPanel et VehicleTable", () => {
  it("liste les zones et centre la carte au clic", async () => {
    const onSelect = vi.fn();
    render(<ZonesPanel zones={ZONES} onSelect={onSelect} />);
    expect(screen.getAllByRole("listitem")).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Centrer la carte sur la zone 2" }));
    expect(onSelect).toHaveBeenCalledWith(ZONES[1]);
  });

  it("indique l'absence de zone", () => {
    render(<ZonesPanel zones={[]} onSelect={vi.fn()} />);
    expect(screen.getByText(/Aucune zone prioritaire/)).toBeInTheDocument();
  });

  it("propose de réinitialiser quand les filtres ne laissent aucun véhicule", async () => {
    const onReset = vi.fn();
    render(<VehicleTable vehicles={[]} total={0} onSelect={vi.fn()} onReset={onReset} />);
    expect(screen.getByText("Aucun véhicule ne correspond à ces filtres.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Réinitialiser les filtres" }));
    expect(onReset).toHaveBeenCalledOnce();
  });

  it("marque la zone sélectionnée", () => {
    render(<ZonesPanel zones={ZONES} selectedId="2:2" onSelect={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Centrer la carte sur la zone 2" })).toHaveAttribute("aria-current", "true");
    expect(screen.getByRole("button", { name: "Centrer la carte sur la zone 1" })).not.toHaveAttribute("aria-current");
  });

  it("affiche les véhicules et sélectionne au clic ou au clavier", async () => {
    const onSelect = vi.fn();
    render(<VehicleTable vehicles={[VEHICLE, { ...VEHICLE, vehicle_id: "x2", status: "custom" }]} total={2} onSelect={onSelect} />);
    expect(screen.getAllByText("9 % · Critique")).toHaveLength(2);
    expect(screen.getByText("custom")).toBeInTheDocument();
    await userEvent.click(screen.getByText("e059e0ee"));
    fireEvent.keyDown(screen.getByText("x2").closest("tr"), { key: "Enter" });
    expect(onSelect).toHaveBeenCalledTimes(2);
  });
});

describe("App", () => {
  const data = {
    overview: { kpis: KPIS, recharge_zones: ZONES, battery_distribution: [], range_distribution: [], status_breakdown: [] },
    vehicles: { count: 1, items: [VEHICLE] },
    ingestion: { finished_at: new Date().toISOString(), weather: null },
    vehicleTypes: [],
    timeseries: [],
    historyError: "cassandra indisponible",
  };

  it("assemble le dashboard et relance le chargement quand les filtres changent", async () => {
    const loader = vi.fn().mockResolvedValue(data);
    render(<App loader={loader} />);
    expect(screen.getByText("Chargement de la flotte…")).toBeInTheDocument();
    expect(await screen.findByTestId("map")).toHaveTextContent("1 marqueurs");
    expect(screen.getByTestId("history")).toHaveTextContent("cassandra indisponible");

    await userEvent.click(screen.getByRole("button", { name: "Batterie < 20 %" }));
    await waitFor(() => expect(loader).toHaveBeenLastCalledWith(
      expect.objectContaining({ batteryMax: 20 }), expect.anything()));

    await userEvent.click(screen.getByRole("button", { name: "Centrer la carte sur la zone 1" }));
    expect(screen.getByTestId("map")).toHaveTextContent("focus 16");
    expect(screen.getByTestId("map")).toHaveTextContent("zone 1:1");
    await userEvent.click(screen.getByText("e059e0ee"));
    expect(screen.getByTestId("map")).toHaveTextContent("focus 18");
    await userEvent.click(screen.getByLabelText("Auto (60 s)"));
  });

  it("réinitialise les filtres depuis l'état vide du tableau", async () => {
    const empty = { ...data, vehicles: { count: 0, items: [] } };
    const loader = vi.fn().mockResolvedValue(empty);
    render(<App loader={loader} />);
    await userEvent.click(await screen.findByRole("button", { name: "Batterie < 20 %" }));
    await userEvent.click(await screen.findByRole("button", { name: "Réinitialiser les filtres" }));
    await waitFor(() => expect(loader).toHaveBeenLastCalledWith(
      expect.objectContaining({ batteryMax: 100 }), expect.anything()));
  });

  it("affiche une alerte quand l'API est indisponible", async () => {
    render(<App loader={vi.fn().mockRejectedValue(new Error("postgres indisponible"))} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("postgres indisponible");
  });
});
