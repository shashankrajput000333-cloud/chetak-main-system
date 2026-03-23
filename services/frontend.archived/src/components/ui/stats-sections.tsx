/**
 * StatsSections — stat cards with subtle gradient overlays.
 * Designed for KPI rows. Pairs well with NumberTicker.
 */
import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

interface StatsCardProps {
  label: string;
  value: ReactNode;
  icon?: ReactNode;
  trend?: "up" | "down" | "neutral";
  className?: string;
  /** Optional secondary line (sub-value or delta) */
  subValue?: ReactNode;
}

const gradientMap: Record<string, React.CSSProperties> = {
  up: { background: "linear-gradient(135deg, rgba(16,185,129,0.06) 0%, transparent 60%)" },
  down: { background: "linear-gradient(135deg, rgba(239,68,68,0.06) 0%, transparent 60%)" },
  neutral: {},
};

export function StatsCard({
  label,
  value,
  icon,
  trend = "neutral",
  className,
  subValue,
}: StatsCardProps) {
  return (
    <div
      className={cn(
        "relative overflow-hidden rounded-xl border border-border bg-card p-4 transition-shadow duration-200",
        "hover:shadow-lg hover:shadow-primary/5",
        className,
      )}
      style={gradientMap[trend]}
    >
      <div className="flex items-center justify-between">
        <span className="text-[11px] text-muted-foreground uppercase tracking-wider font-medium">
          {label}
        </span>
        {icon && (
          <div
            className={cn(
              "h-4 w-4",
              trend === "up" && "text-profit",
              trend === "down" && "text-loss",
              trend === "neutral" && "text-muted-foreground",
            )}
          >
            {icon}
          </div>
        )}
      </div>
      <div className="mt-1.5">
        <div
          className={cn(
            "font-mono-price text-xl font-bold",
            trend === "up" && "text-profit",
            trend === "down" && "text-loss",
          )}
        >
          {value}
        </div>
        {subValue && (
          <div className="mt-0.5 text-xs text-muted-foreground">{subValue}</div>
        )}
      </div>
    </div>
  );
}

interface StatsSectionProps {
  children: ReactNode;
  className?: string;
}

export function StatsSection({ children, className }: StatsSectionProps) {
  return (
    <div
      className={cn(
        "grid grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-5",
        className,
      )}
    >
      {children}
    </div>
  );
}
