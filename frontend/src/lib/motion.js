import { useEffect, useRef, useState } from "react";

const QUERY = "(prefers-reduced-motion: reduce)";

export function prefersReducedMotion() {
  return typeof window !== "undefined" && typeof window.matchMedia === "function"
    ? window.matchMedia(QUERY).matches
    : false;
}

export function usePrefersReducedMotion() {
  const [reduced, setReduced] = useState(prefersReducedMotion);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return undefined;
    const media = window.matchMedia(QUERY);
    const onChange = () => setReduced(media.matches);
    media.addEventListener("change", onChange);
    return () => media.removeEventListener("change", onChange);
  }, []);
  return reduced;
}

/** Décélération exponentielle : arrivée franche, sans rebond. */
export const easeOutExpo = (t) => (t >= 1 ? 1 : 1 - 2 ** (-10 * t));

/**
 * Fait glisser un nombre de son ancienne à sa nouvelle valeur. Premier rendu et
 * mouvement réduit : la valeur finale s'affiche immédiatement.
 */
export function useAnimatedNumber(target, { duration = 650, decimals = 0, reduced = false } = {}) {
  const [shown, setShown] = useState(target);
  const previous = useRef(target);

  useEffect(() => {
    const from = previous.current;
    previous.current = target;
    if (reduced || from === null || from === undefined || target === null || target === undefined
        || from === target) {
      setShown(target);
      return undefined;
    }
    const factor = 10 ** decimals;
    const start = performance.now();
    let frame;
    const step = (now) => {
      // Le premier horodatage rAF peut précéder `start` : sans borne basse, easeOutExpo
      // d'un temps négatif enverrait la valeur dans la mauvaise direction
      const progress = Math.min(1, Math.max(0, (now - start) / duration));
      const value = from + (target - from) * easeOutExpo(progress);
      setShown(progress === 1 ? target : Math.round(value * factor) / factor);
      if (progress < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [target, duration, decimals, reduced]);

  return shown;
}
