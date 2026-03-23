import { cn } from "@/lib/utils";

/**
 * WidgetPlaceholder — Temporary placeholder for widgets not yet implemented.
 * Will be replaced by actual widget components in WP-2/WP-3.
 */
export function WidgetPlaceholder() {
  return (
    <div
      className={cn(
        "flex items-center justify-center h-full w-full",
        "text-[var(--color-text-muted)] text-sm",
        "border border-dashed border-[var(--color-surface-3)] rounded-lg",
      )}
      data-testid="widget-placeholder"
    >
      Widget coming soon
    </div>
  );
}
