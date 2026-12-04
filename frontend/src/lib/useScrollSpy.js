import { useEffect, useState } from "react";

/** Section visible la plus haute dans la fenêtre (navigation par ancres de l'en-tête). */
export function useScrollSpy(ids, { offset = 140, ready = true } = {}) {
  const [active, setActive] = useState(ids[0]);

  useEffect(() => {
    if (!ready || typeof window.IntersectionObserver !== "function") return undefined;
    const visible = new Map();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) visible.set(entry.target.id, entry.isIntersecting);
        const first = ids.find((id) => visible.get(id));
        if (first) setActive(first);
      },
      { rootMargin: `-${offset}px 0px -55% 0px` },
    );
    for (const id of ids) {
      const element = document.getElementById(id);
      if (element) observer.observe(element);
    }
    return () => observer.disconnect();
  }, [ids, offset, ready]);

  return active;
}
