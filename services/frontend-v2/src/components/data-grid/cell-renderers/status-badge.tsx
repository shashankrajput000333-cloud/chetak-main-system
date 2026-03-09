import { Badge } from "@/components/ui/badge";
import type { ICellRendererParams } from "ag-grid-community";

const STATUS_COLORS: Record<string, string> = {
  new: "bg-[var(--color-info-bg)] text-[var(--color-info)]",
  submitted: "bg-[var(--color-info-bg)] text-[var(--color-info)]",
  partial: "bg-[var(--color-warn-bg)] text-[var(--color-warn)]",
  filled: "bg-[var(--color-profit-bg)] text-[var(--color-profit)]",
  cancelled: "bg-[var(--color-surface-3)] text-[var(--color-text-secondary)]",
  rejected: "bg-[var(--color-loss-bg)] text-[var(--color-loss)]",
};

export function StatusBadge(props: ICellRendererParams) {
  const value = String(props.value ?? "");
  const colorClass = STATUS_COLORS[value] ?? "";
  return (
    <Badge variant="outline" className={colorClass}>
      {value}
    </Badge>
  );
}
