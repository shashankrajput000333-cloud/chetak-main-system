/**
 * GlassmorphismOverlay — backdrop-blur modal wrapper.
 * Wraps content in a frosted glass panel.
 */
import { cn } from "@/lib/utils";
import type { ReactNode, HTMLAttributes } from "react";

interface GlassmorphismOverlayProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  className?: string;
  /** Blur intensity (default "md": 12px) */
  blur?: "sm" | "md" | "lg";
}

const blurMap = {
  sm: "backdrop-blur-sm",
  md: "backdrop-blur-md",
  lg: "backdrop-blur-lg",
};

export function GlassmorphismOverlay({
  children,
  className,
  blur = "md",
  ...props
}: GlassmorphismOverlayProps) {
  return (
    <div
      className={cn(
        blurMap[blur],
        "bg-card/60 border border-white/5 rounded-xl",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}
