/**
 * Spotlight — mouse-following radial gradient overlay.
 * Aceternity-inspired. Tracks pointer within the container.
 */
import { useRef, useState, useCallback } from "react";
import { cn } from "@/lib/utils";
import type { ReactNode, MouseEvent } from "react";

interface SpotlightProps {
  children: ReactNode;
  className?: string;
  /** Spotlight radius in px (default 200) */
  radius?: number;
  /** Spotlight color (default primary blue at 8% opacity) */
  color?: string;
}

export function Spotlight({
  children,
  className,
  radius = 200,
  color = "rgba(59, 130, 246, 0.08)",
}: SpotlightProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [position, setPosition] = useState({ x: -999, y: -999 });
  const [opacity, setOpacity] = useState(0);

  const handleMouseMove = useCallback(
    (e: MouseEvent<HTMLDivElement>) => {
      if (!containerRef.current) return;
      const rect = containerRef.current.getBoundingClientRect();
      setPosition({ x: e.clientX - rect.left, y: e.clientY - rect.top });
      setOpacity(1);
    },
    [],
  );

  const handleMouseLeave = useCallback(() => {
    setOpacity(0);
  }, []);

  return (
    <div
      ref={containerRef}
      className={cn("relative overflow-hidden", className)}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
    >
      <div
        className="pointer-events-none absolute inset-0 z-10 transition-opacity duration-300"
        style={{
          opacity,
          background: `radial-gradient(${radius}px circle at ${position.x}px ${position.y}px, ${color}, transparent 80%)`,
        }}
        aria-hidden
      />
      <div className="relative z-0">{children}</div>
    </div>
  );
}
