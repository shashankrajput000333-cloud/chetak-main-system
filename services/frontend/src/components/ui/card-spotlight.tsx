/**
 * CardSpotlight — card with a mouse-following spotlight gradient on hover.
 * Aceternity-inspired, built on top of the existing Card component.
 */
import { useRef, useState, useCallback } from "react";
import { cn } from "@/lib/utils";
import type { ReactNode, MouseEvent, HTMLAttributes } from "react";

interface CardSpotlightProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  className?: string;
  /** Spotlight radius in px (default 180) */
  radius?: number;
  /** Spotlight color */
  color?: string;
}

export function CardSpotlight({
  children,
  className,
  radius = 180,
  color = "rgba(59, 130, 246, 0.07)",
  ...props
}: CardSpotlightProps) {
  const ref = useRef<HTMLDivElement>(null);
  const [pos, setPos] = useState({ x: 0, y: 0 });
  const [opacity, setOpacity] = useState(0);

  const handleMouseMove = useCallback(
    (e: MouseEvent<HTMLDivElement>) => {
      if (!ref.current) return;
      const rect = ref.current.getBoundingClientRect();
      setPos({ x: e.clientX - rect.left, y: e.clientY - rect.top });
      setOpacity(1);
    },
    [],
  );

  const handleMouseLeave = useCallback(() => setOpacity(0), []);

  return (
    <div
      ref={ref}
      className={cn(
        "relative overflow-hidden rounded-xl border border-border bg-card transition-shadow duration-200",
        "hover:shadow-lg hover:shadow-primary/5",
        className,
      )}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      {...props}
    >
      <div
        className="pointer-events-none absolute inset-0 z-10 transition-opacity duration-300"
        style={{
          opacity,
          background: `radial-gradient(${radius}px circle at ${pos.x}px ${pos.y}px, ${color}, transparent 80%)`,
        }}
        aria-hidden
      />
      <div className="relative z-0">{children}</div>
    </div>
  );
}
