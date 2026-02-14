import { clsx } from "clsx";
import type { ReactNode } from "react";
import { ArrowDown, ArrowUp, Minus } from "lucide-react";

export type DeltaType = "up" | "down" | "neutral";

export interface StatCardProps {
  label: string;
  value: string | number;
  delta?: string;
  deltaType?: DeltaType;
  icon?: ReactNode;
  className?: string;
}

const deltaStyles: Record<DeltaType, string> = {
  up: "text-emerald-500",
  down: "text-red-500",
  neutral: "text-slate-400",
};

const DeltaIcon = ({ type }: { type: DeltaType }) => {
  switch (type) {
    case "up":
      return <ArrowUp className="h-4 w-4 shrink-0" aria-hidden />;
    case "down":
      return <ArrowDown className="h-4 w-4 shrink-0" aria-hidden />;
    case "neutral":
      return <Minus className="h-4 w-4 shrink-0" aria-hidden />;
  }
};

const StatCard = ({
  label,
  value,
  delta,
  deltaType = "neutral",
  icon,
  className,
}: StatCardProps) => {
  return (
    <div
      className={clsx(
        "rounded-xl border border-slate-700/50 bg-surface-800 p-5",
        className
      )}
    >
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-slate-400">{label}</p>
          <p className="mt-1 font-mono-price text-xl font-semibold text-slate-200">
            {value}
          </p>
          {delta !== undefined && (
            <div
              className={clsx(
                "mt-1.5 flex items-center gap-1 text-sm font-medium",
                deltaStyles[deltaType]
              )}
            >
              <DeltaIcon type={deltaType} />
              <span>{delta}</span>
            </div>
          )}
        </div>
        {icon && (
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-surface-700/50 text-slate-400">
            {icon}
          </div>
        )}
      </div>
    </div>
  );
};

export default StatCard;
