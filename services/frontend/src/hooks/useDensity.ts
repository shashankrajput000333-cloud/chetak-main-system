import { useEffect } from "react";
import { useUIStore, type Density } from "@/stores/ui.store";

/**
 * useDensity — Reads density from UI store and applies the data-density
 * attribute to the document root element.
 *
 * Call this once in AppShell to keep the root attribute in sync with store.
 *
 * @returns { density, setDensity }
 */
export function useDensity() {
  const density = useUIStore((s) => s.density);
  const setDensity = useUIStore((s) => s.setDensity);

  useEffect(() => {
    document.documentElement.setAttribute("data-density", density);
  }, [density]);

  return { density, setDensity };
}

/**
 * Cycle through density values: compact -> normal -> relaxed -> compact
 */
export function cycleDensity(current: Density): Density {
  const order: Density[] = ["compact", "normal", "relaxed"];
  const idx = order.indexOf(current);
  return order[(idx + 1) % order.length];
}
