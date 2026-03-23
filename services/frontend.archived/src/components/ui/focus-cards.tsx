/**
 * FocusCards — blur non-hovered siblings for a spotlight effect.
 * Parent manages which child index is "focused"; non-focused cards blur.
 */
import { useState, useCallback } from "react";
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface FocusCardsProps {
  children: ReactNode[];
  className?: string;
  /** CSS grid classes (default: responsive 4-col) */
  gridClassName?: string;
  /** Blur amount for non-hovered items in px (default 3) */
  blurAmount?: number;
}

export function FocusCards({
  children,
  className,
  gridClassName = "grid grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-4",
  blurAmount = 3,
}: FocusCardsProps) {
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null);

  const handleMouseEnter = useCallback((i: number) => setHoveredIndex(i), []);
  const handleMouseLeave = useCallback(() => setHoveredIndex(null), []);

  return (
    <div className={cn(gridClassName, className)}>
      {children.map((child, i) => (
        <div
          key={i}
          className="transition-all duration-200"
          style={{
            filter:
              hoveredIndex !== null && hoveredIndex !== i
                ? `blur(${blurAmount}px)`
                : "none",
            opacity: hoveredIndex !== null && hoveredIndex !== i ? 0.7 : 1,
          }}
          onMouseEnter={() => handleMouseEnter(i)}
          onMouseLeave={handleMouseLeave}
        >
          {child}
        </div>
      ))}
    </div>
  );
}
