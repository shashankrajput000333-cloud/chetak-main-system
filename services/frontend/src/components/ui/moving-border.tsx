/**
 * MovingBorder — rotating gradient border effect.
 * Used for kill switch ACTIVE state.
 * Uses CSS @property + conic-gradient animation from globals.css.
 */
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface MovingBorderProps {
  children: ReactNode;
  className?: string;
  /** Border width (default 2) */
  borderWidth?: number;
  /** Primary color of the rotating border */
  color?: string;
  /** Animation duration in seconds (default 3) */
  duration?: number;
  /** Border radius (default rounded-xl) */
  borderRadius?: string;
}

export function MovingBorder({
  children,
  className,
  borderWidth = 2,
  color = "var(--color-critical)",
  duration = 3,
  borderRadius = "0.75rem",
}: MovingBorderProps) {
  return (
    <div
      className={cn("relative", className)}
      style={{ borderRadius }}
    >
      {/* Rotating conic gradient border */}
      <div
        className="absolute inset-0 overflow-hidden"
        style={{ borderRadius, padding: borderWidth }}
      >
        <div
          className="absolute inset-[-100%]"
          style={{
            background: `conic-gradient(from 0deg, transparent 60%, ${color} 80%, transparent 100%)`,
            animation: `border-rotate ${duration}s linear infinite`,
            borderRadius: "inherit",
          }}
        />
        {/* Inner fill to mask center */}
        <div
          className="absolute bg-card"
          style={{
            inset: borderWidth,
            borderRadius: `calc(${borderRadius} - ${borderWidth}px)`,
          }}
        />
      </div>
      <div className="relative z-10">{children}</div>
    </div>
  );
}
