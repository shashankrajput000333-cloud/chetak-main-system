/**
 * Backward-compatible Card wrapper.
 * Maps old API (title, actions) to shadcn Card composition.
 * Will be removed when all pages are rewritten in Phase 2-3.
 */
import type { ReactNode } from "react";
import {
  Card as ShadcnCard,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { cn } from "@/lib/utils";

interface LegacyCardProps {
  title?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  className?: string;
}

export function LegacyCard({ title, actions, children, className }: LegacyCardProps) {
  return (
    <ShadcnCard className={cn(className)}>
      {(title || actions) && (
        <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
          {title && (
            typeof title === "string" ? (
              <CardTitle className="text-base font-semibold">{title}</CardTitle>
            ) : (
              <div className="text-base font-semibold">{title}</div>
            )
          )}
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </CardHeader>
      )}
      <CardContent>{children}</CardContent>
    </ShadcnCard>
  );
}
