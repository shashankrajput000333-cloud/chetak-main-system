/**
 * Backward-compatible Badge wrapper.
 * Maps old variant names to shadcn Badge variants.
 * Will be removed when all pages are rewritten in Phase 2-3.
 */
import type { ComponentProps, ReactNode } from "react";
import { Badge as ShadcnBadge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export type LegacyBadgeVariant =
  | "active" | "paused" | "stopped" | "error" | "pending" | "info"
  | "default" | "secondary" | "destructive" | "outline";

type ShadcnVariant = ComponentProps<typeof ShadcnBadge>["variant"];

const VARIANT_MAP: Record<string, ShadcnVariant> = {
  active: "default",
  paused: "secondary",
  stopped: "secondary",
  error: "destructive",
  pending: "outline",
  info: "secondary",
  default: "default",
  secondary: "secondary",
  destructive: "destructive",
  outline: "outline",
};

const CUSTOM_CLASSES: Record<string, string> = {
  active: "bg-profit/15 text-profit border-profit/30",
  paused: "bg-warn/15 text-warn border-warn/30",
  stopped: "bg-muted-foreground/15 text-muted-foreground",
  error: "bg-destructive/15 text-destructive",
  pending: "bg-info/15 text-info border-info/30",
  info: "bg-info/15 text-info border-info/30",
};

interface LegacyBadgeProps {
  variant?: LegacyBadgeVariant;
  children?: ReactNode;
  className?: string;
}

export function LegacyBadge({ variant = "default", children, className }: LegacyBadgeProps) {
  const mapped = VARIANT_MAP[variant] ?? "default";
  const custom = CUSTOM_CLASSES[variant];

  return (
    <ShadcnBadge variant={mapped} className={cn(custom, className)}>
      {children}
    </ShadcnBadge>
  );
}
