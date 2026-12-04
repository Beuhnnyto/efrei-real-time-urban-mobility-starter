import { act, render, renderHook, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import KpiGrid, { DELTA_VISIBLE_MS } from "../components/KpiGrid.jsx";
import { PALETTE, applyTheme } from "../theme.js";
import { formatDelta, niceStep, paddedDomain } from "./format.js";
import { easeOutExpo, prefersReducedMotion, useAnimatedNumber, usePrefersReducedMotion } from "./motion.js";

const KPIS = {
  total: 100, available: 90, availability_rate: 90, avg_battery_pct: 50, critical: 10,
  disabled: 4, reserved: 6, avg_range_km: 40, stale: 0,
};

function mockMatchMedia(matches) {
  const listeners = new Set();
  window.matchMedia = vi.fn(() => ({
    matches,
    addEventListener: (_, fn) => listeners.add(fn),
    removeEventListener: (_, fn) => listeners.delete(fn),
  }));
  return listeners;
}

afterEach(() => {
  delete window.matchMedia;
  vi.useRealTimers();
});

describe("domaines et écarts", () => {
  it("n'exagère pas une variation minime et aligne les graduations", () => {
    expect(paddedDomain([53.5, 53.4], 10, [0, 100])).toEqual([45, 65]);
    expect(paddedDomain([2, 98], 10, [0, 100])).toEqual([0, 100]);
    expect(paddedDomain([null, undefined], 10)).toEqual(["auto", "auto"]);
    const [lo, hi] = paddedDomain([5000, 5040], 250);
    expect([lo, hi]).toEqual([4800, 5200]);
    expect((hi - lo) % 4).toBe(0);
    expect(niceStep(0.3)).toBe(0.5);
    expect(niceStep(74)).toBe(100);
    expect(niceStep(0)).toBe(1);
  });

  it("formate les écarts signés et ignore les écarts nuls", () => {
    expect(formatDelta(12)).toBe("+12");
    expect(formatDelta(-3)).toBe("−3");
    expect(formatDelta(0.04, 1)).toBeNull();
    expect(formatDelta(-0.26, 1)).toBe("−0,3");
  });
});

describe("mouvement", () => {
  it("décélère sans dépasser la cible", () => {
    expect(easeOutExpo(0)).toBe(0);
    expect(easeOutExpo(0.5)).toBeGreaterThan(0.9);
    expect(easeOutExpo(1)).toBe(1);
  });

  it("lit et suit la préférence de mouvement réduit", () => {
    expect(prefersReducedMotion()).toBe(false);
    const listeners = mockMatchMedia(true);
    const { result, unmount } = renderHook(() => usePrefersReducedMotion());
    expect(result.current).toBe(true);
    expect(listeners.size).toBe(1);
    unmount();
    expect(listeners.size).toBe(0);
  });

  it("interpole un nombre jusqu'à sa nouvelle valeur", async () => {
    vi.useFakeTimers({ toFake: ["requestAnimationFrame", "cancelAnimationFrame", "performance"] });
    const { result, rerender } = renderHook(({ v }) => useAnimatedNumber(v, { duration: 100, decimals: 2 }),
      { initialProps: { v: 10 } });
    expect(result.current).toBe(10);
    rerender({ v: 20 });
    await act(async () => { vi.advanceTimersByTime(20); });
    expect(result.current).toBeGreaterThan(10);
    expect(result.current).toBeLessThan(20);
    await act(async () => { vi.advanceTimersByTime(200); });
    expect(result.current).toBe(20);
  });

  it("ne part jamais dans la mauvaise direction si le premier frame précède le départ", async () => {
    let frameCb;
    vi.spyOn(globalThis, "requestAnimationFrame").mockImplementation((cb) => { frameCb = cb; return 1; });
    vi.spyOn(performance, "now").mockReturnValue(1000);
    const { result, rerender } = renderHook(({ v }) => useAnimatedNumber(v, { duration: 100 }),
      { initialProps: { v: 5000 } });
    rerender({ v: 4988 });
    act(() => frameCb(990)); // horodatage rAF antérieur à start
    expect(result.current).toBe(5000);
    vi.restoreAllMocks();
  });

  it("saute directement à la valeur en mouvement réduit", () => {
    const { result, rerender } = renderHook(({ v }) => useAnimatedNumber(v, { reduced: true }),
      { initialProps: { v: 1 } });
    rerender({ v: 7 });
    expect(result.current).toBe(7);
  });
});

describe("écart entre deux collectes", () => {
  it("s'affiche pour une nouvelle collecte, avec le bon sens, puis disparaît", () => {
    vi.useFakeTimers();
    mockMatchMedia(true); // pas d'interpolation : valeurs finales immédiates
    const { rerender } = render(<KpiGrid kpis={KPIS} revision="t1" scope="" />);
    expect(document.querySelector(".kpi-delta")).toBeNull();

    rerender(<KpiGrid kpis={{ ...KPIS, critical: 14, available: 95 }} revision="t2" scope="" />);
    expect(screen.getByLabelText("+4 depuis la collecte précédente")).toHaveClass("kpi-delta-worse");
    expect(screen.getByLabelText("+5 depuis la collecte précédente")).toHaveClass("kpi-delta-better");

    act(() => { vi.advanceTimersByTime(DELTA_VISIBLE_MS); });
    expect(document.querySelector(".kpi-delta")).toBeNull();
  });

  it("ne confond pas un changement de filtre avec une nouvelle collecte", () => {
    mockMatchMedia(true);
    const { rerender } = render(<KpiGrid kpis={KPIS} revision="t1" scope="" />);
    rerender(<KpiGrid kpis={{ ...KPIS, critical: 3 }} revision="t2" scope="battery_max=20" />);
    expect(document.querySelector(".kpi-delta")).toBeNull();
  });
});

describe("thème", () => {
  it("expose la palette en variables CSS", () => {
    const root = document.createElement("div");
    applyTheme(root);
    expect(root.style.getPropertyValue("--line-text")).toBe(PALETTE.lineText);
    expect(root.style.getPropertyValue("--ink2")).toBe(PALETTE.ink2);
  });
});
