/**
 * BentoGrid — CSS grid with varying cell sizes for data-dense layouts.
 * Aceternity-inspired, but simplified for KPI cards.
 */
import { cn } from "@/lib/utils";
import type { ReactNode, HTMLAttributes } from "react";

interface BentoGridProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  className?: string;
}

export function BentoGrid({ children, className, ...props }: BentoGridProps) {
  return (
    <div
      className={cn(
        "grid auto-rows-[minmax(8rem,auto)] grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-5",
        className,
      )}
      {...props}
    >
      {children}
    </div>
  );
}

interface BentoGridItemProps extends HTMLAttributes<HTMLDivElement> {
  children: ReactNode;
  className?: string;
  /** Span columns (default 1) */
  colSpan?: number;
  /** Span rows (default 1) */
  rowSpan?: number;
}

export function BentoGridItem({
  children,
  className,
  colSpan = 1,
  rowSpan = 1,
  ...props
}: BentoGridItemProps) {
  return (
    <div
      className={cn(
        "rounded-xl border border-border bg-card p-4 transition-shadow duration-200",
        "hover:shadow-lg hover:shadow-primary/5",
        className,
      )}
      style={{
        gridColumn: colSpan > 1 ? `span ${colSpan}` : undefined,
        gridRow: rowSpan > 1 ? `span ${rowSpan}` : undefined,
      }}
      {...props}
    >
      {children}
    </div>
  );
}
