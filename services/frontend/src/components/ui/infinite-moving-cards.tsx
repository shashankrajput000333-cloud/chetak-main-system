/**
 * InfiniteMovingCards — horizontal scrolling card strip.
 * Aceternity-inspired. Duplicates children for seamless loop.
 * Pauses on hover via CSS (infinite-scroll-track class).
 */
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface InfiniteMovingCardsProps {
  children: ReactNode[];
  className?: string;
  /** Scroll speed in seconds (default 30) */
  speed?: number;
  /** Scroll direction */
  direction?: "left" | "right";
}

export function InfiniteMovingCards({
  children,
  className,
  speed = 30,
  direction = "left",
}: InfiniteMovingCardsProps) {
  if (children.length === 0) return null;

  return (
    <div className={cn("overflow-hidden", className)}>
      <div
        className="infinite-scroll-track flex w-max gap-3"
        style={{
          animationDuration: `${speed}s`,
          animationDirection: direction === "right" ? "reverse" : "normal",
        }}
      >
        {/* Original + duplicate for seamless loop */}
        {children.map((child, i) => (
          <div key={`a-${i}`} className="shrink-0">
            {child}
          </div>
        ))}
        {children.map((child, i) => (
          <div key={`b-${i}`} className="shrink-0" aria-hidden>
            {child}
          </div>
        ))}
      </div>
    </div>
  );
}
