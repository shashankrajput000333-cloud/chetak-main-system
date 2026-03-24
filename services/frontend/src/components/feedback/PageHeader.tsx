import { type ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";

/**
 * PageHeader — Standardized institutional page header.
 *
 * Provides consistent structure across all pages:
 * - Icon + title + subtitle
 * - Optional status badge
 * - Optional KPI metric strip on the right
 * - Separator below
 */
interface PageHeaderProps {
  icon: ReactNode;
  title: string;
  subtitle: string;
  badge?: { label: string; icon?: ReactNode; variant?: "default" | "secondary" | "outline" | "destructive" };
  rightLabel?: string;
  metrics?: Array<{ label: string; value: string; colorClass?: string }>;
  children?: ReactNode;
}

export function PageHeader({
  icon,
  title,
  subtitle,
  badge,
  rightLabel,
  metrics,
  children,
}: PageHeaderProps) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between px-1">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-[var(--color-primary-muted)]">
            {icon}
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-lg font-semibold text-[var(--color-text-primary)] leading-tight">
                {title}
              </h1>
              {badge && (
                <Badge
                  variant={badge.variant ?? "outline"}
                  className="text-[9px] font-mono gap-1"
                >
                  {badge.icon}
                  {badge.label}
                </Badge>
              )}
            </div>
            <p className="text-xs text-[var(--color-text-secondary)] mt-0.5">
              {subtitle}
            </p>
          </div>
        </div>

        {/* Right side: metrics strip or label */}
        <div className="flex items-center gap-4">
          {metrics?.map((m, idx) => (
            <div key={m.label} className="flex items-center gap-4">
              {idx > 0 && (
                <div className="w-px h-8 bg-[var(--color-surface-3)]" />
              )}
              <div className="text-right">
                <p className="text-[10px] uppercase text-[var(--color-text-muted)] tracking-wider leading-tight">
                  {m.label}
                </p>
                <p
                  className={`text-sm font-mono font-semibold leading-tight ${m.colorClass ?? "text-[var(--color-text-primary)]"}`}
                >
                  {m.value}
                </p>
              </div>
            </div>
          ))}
          {rightLabel && (
            <span className="text-[10px] text-[var(--color-text-muted)] font-mono">
              {rightLabel}
            </span>
          )}
          {children}
        </div>
      </div>
      <Separator className="bg-[var(--color-surface-3)]" />
    </div>
  );
}
