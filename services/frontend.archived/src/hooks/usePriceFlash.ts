import { useState, useRef, useEffect } from "react";

/**
 * Tracks value changes by key and returns a flash direction map.
 * Automatically clears flashes after 600ms.
 */
export function usePriceFlash<T extends string | number>(
  items: Array<{ key: string; value: T }>,
): Map<string, "up" | "down"> {
  const prevRef = useRef<Map<string, T>>(new Map());
  const [flashMap, setFlashMap] = useState<Map<string, "up" | "down">>(new Map());

  useEffect(() => {
    const prev = prevRef.current;
    const newFlashes = new Map<string, "up" | "down">();
    for (const { key, value } of items) {
      const oldValue = prev.get(key);
      if (oldValue !== undefined && oldValue !== value) {
        newFlashes.set(key, value > oldValue ? "up" : "down");
      }
      prev.set(key, value);
    }
    if (newFlashes.size > 0) {
      setFlashMap(newFlashes);
      const timer = setTimeout(() => setFlashMap(new Map()), 600);
      return () => clearTimeout(timer);
    }
  }, [items]);

  return flashMap;
}
