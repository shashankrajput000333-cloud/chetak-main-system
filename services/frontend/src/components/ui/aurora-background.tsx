/**
 * AuroraBackground — animated gradient mesh overlay.
 * Aceternity-inspired copy-paste component using CSS animation.
 */
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface AuroraBackgroundProps {
  children?: ReactNode;
  className?: string;
  /** Show the aurora animation (default true) */
  showRadialGradient?: boolean;
}

export function AuroraBackground({
  children,
  className,
  showRadialGradient = true,
}: AuroraBackgroundProps) {
  return (
    <div className={cn("relative overflow-hidden rounded-xl", className)}>
      {/* Animated gradient mesh */}
      <div
        className="aurora-bg absolute inset-0 pointer-events-none"
        aria-hidden
      />
      {/* Radial vignette to focus eye toward center */}
      {showRadialGradient && (
        <div
          className="absolute inset-0 pointer-events-none"
          style={{
            background:
              "radial-gradient(ellipse at 50% 0%, transparent 50%, var(--color-background) 100%)",
          }}
          aria-hidden
        />
      )}
      <div className="relative z-10">{children}</div>
    </div>
  );
}
