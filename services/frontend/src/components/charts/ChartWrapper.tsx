import type { ReactNode } from "react";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface ChartWrapperProps {
  /** Whether data is loading */
  isLoading?: boolean;
  /** Error object from data fetching */
  error?: Error | null;
  /** Whether data array is empty */
  isEmpty?: boolean;
  /** Retry function for error state */
  onRetry?: () => void;
  /** Chart height class (default: h-64) */
  heightClass?: string;
  /** Children to render when data is available */
  children: ReactNode;
  /** Optional test ID */
  testId?: string;
}

/**
 * ChartWrapper — Shared loading/error/empty state handler for all chart components.
 *
 * Renders:
 * - Skeleton while loading
 * - Error message with retry button on error
 * - "No data available" when empty
 * - Children when data is available
 */
export function ChartWrapper({
  isLoading,
  error,
  isEmpty,
  onRetry,
  heightClass = "h-64",
  children,
  testId,
}: ChartWrapperProps) {
  if (isLoading) {
    return (
      <div
        className={cn("w-full", heightClass)}
        data-testid={testId ? `${testId}-loading` : "chart-loading"}
      >
        <Skeleton className="h-full w-full bg-[var(--color-surface-2)]" />
      </div>
    );
  }

  if (error) {
    return (
      <div
        className={cn(
          "flex flex-col items-center justify-center gap-3 w-full",
          heightClass,
          "text-[var(--color-text-muted)]",
        )}
        data-testid={testId ? `${testId}-error` : "chart-error"}
      >
        <p className="text-sm">Failed to load chart data</p>
        {onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry}>
            Retry
          </Button>
        )}
      </div>
    );
  }

  if (isEmpty) {
    return (
      <div
        className={cn(
          "flex items-center justify-center w-full",
          heightClass,
          "text-[var(--color-text-muted)] text-sm",
        )}
        data-testid={testId ? `${testId}-empty` : "chart-empty"}
      >
        No data available
      </div>
    );
  }

  return (
    <div
      className={cn("w-full", heightClass)}
      data-testid={testId ?? "chart-container"}
    >
      {children}
    </div>
  );
}
