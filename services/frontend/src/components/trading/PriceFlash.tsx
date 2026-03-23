import { useEffect, useRef, useState } from "react";
import { cn } from "@/lib/utils";

type FlashDirection = "up" | "down" | "none";

interface PriceFlashProps {
  /** Current numeric value */
  value: number;
  /** Previous value (for comparison). If omitted, flash is computed internally. */
  previousValue?: number;
  /** Format function for display (default: value.toFixed(2)) */
  format?: (v: number) => string;
  /** Additional CSS class */
  className?: string;
}

/**
 * PriceFlash — Displays a number that flashes green on increase, red on decrease.
 *
 * Uses CSS keyframe animations from design-tokens/animations.css:
 * - animate-price-flash-up (green flash, 0.6s)
 * - animate-price-flash-down (red flash, 0.6s)
 *
 * For monospace price display, add `font-mono` to className.
 */
export function PriceFlash({
  value,
  previousValue,
  format = (v) => v.toFixed(2),
  className,
}: PriceFlashProps) {
  const prevRef = useRef<number>(value);
  const [flash, setFlash] = useState<FlashDirection>("none");
  const [animKey, setAnimKey] = useState(0);

  useEffect(() => {
    const prev = previousValue ?? prevRef.current;

    if (value > prev) {
      setFlash("up");
      setAnimKey((k) => k + 1);
    } else if (value < prev) {
      setFlash("down");
      setAnimKey((k) => k + 1);
    }

    prevRef.current = value;
  }, [value, previousValue]);

  const colorClass =
    flash === "up"
      ? "text-[var(--color-profit)]"
      : flash === "down"
        ? "text-[var(--color-loss)]"
        : "text-[var(--color-text-primary)]";

  const animClass =
    flash === "up"
      ? "animate-price-flash-up"
      : flash === "down"
        ? "animate-price-flash-down"
        : "";

  return (
    <span
      key={animKey}
      className={cn(
        "inline-block px-1 rounded-sm transition-colors duration-200",
        colorClass,
        animClass,
        className,
      )}
      data-testid="price-flash"
    >
      {format(value)}
    </span>
  );
}
