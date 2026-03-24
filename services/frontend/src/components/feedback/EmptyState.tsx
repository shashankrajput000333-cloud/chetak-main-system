import { type ReactNode } from "react";
import { InboxIcon } from "lucide-react";

/**
 * EmptyState — Productized empty state for pages/widgets.
 *
 * Replaces generic "No data" text with a structured,
 * institutional-quality placeholder.
 */
interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: EmptyStateProps) {
  return (
    <div
      className="flex flex-col items-center justify-center py-12 px-6 text-center"
      data-testid="empty-state"
    >
      <div className="flex items-center justify-center w-12 h-12 rounded-xl bg-[var(--color-surface-2)] border border-[var(--color-surface-3)] mb-3">
        {icon ?? <InboxIcon className="w-5 h-5 text-[var(--color-text-muted)]" />}
      </div>
      <p className="text-sm font-medium text-[var(--color-text-secondary)] mb-1">
        {title}
      </p>
      {description && (
        <p className="text-xs text-[var(--color-text-muted)] max-w-xs">
          {description}
        </p>
      )}
      {action && <div className="mt-3">{action}</div>}
    </div>
  );
}
