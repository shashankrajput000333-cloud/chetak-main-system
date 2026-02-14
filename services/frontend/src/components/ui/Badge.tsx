import { clsx } from "clsx";
import type { ReactNode } from "react";

export type BadgeVariant =
  | "active"
  | "paused"
  | "stopped"
  | "error"
  | "pending"
  | "info";

export interface BadgeProps {
  variant: BadgeVariant;
  children: ReactNode;
  className?: string;
}

const variantStyles: Record<BadgeVariant, string> = {
  active: "bg-emerald-500/20 text-emerald-400 border-emerald-500/30",
  paused: "bg-amber-500/20 text-amber-400 border-amber-500/30",
  stopped: "bg-slate-500/20 text-slate-400 border-slate-500/30",
  error: "bg-red-500/20 text-red-400 border-red-500/30",
  pending: "bg-indigo-500/20 text-indigo-400 border-indigo-500/30",
  info: "bg-sky-500/20 text-sky-400 border-sky-500/30",
};

const Badge = ({ variant, children, className }: BadgeProps) => {
  return (
    <span
      className={clsx(
        "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium",
        variantStyles[variant],
        className
      )}
    >
      {children}
    </span>
  );
};

export default Badge;
