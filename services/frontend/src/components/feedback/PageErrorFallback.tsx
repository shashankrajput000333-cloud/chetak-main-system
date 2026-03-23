import { useNavigate } from "react-router-dom";
import { Button } from "@/components/ui/button";

interface PageErrorFallbackProps {
  error?: Error | null;
  pageName?: string;
  onRetry?: () => void;
}

/**
 * PageErrorFallback — Rich error fallback shown when a page crashes.
 *
 * Shown inside ErrorBoundary wrapping each page.
 * Provides: error message, retry button, back-to-dashboard navigation.
 */
export function PageErrorFallback({
  error,
  pageName,
  onRetry,
}: PageErrorFallbackProps) {
  const navigate = useNavigate();

  return (
    <div
      className="flex items-center justify-center min-h-[50vh] p-8"
      data-testid="page-error-fallback"
    >
      <div className="text-center max-w-md">
        <div className="w-12 h-12 mx-auto mb-4 rounded-full bg-[var(--color-loss)]/10 flex items-center justify-center">
          <svg
            className="w-6 h-6 text-[var(--color-loss)]"
            fill="none"
            viewBox="0 0 24 24"
            stroke="currentColor"
            strokeWidth={2}
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M12 9v3.75m9-.75a9 9 0 11-18 0 9 9 0 0118 0zm-9 3.75h.008v.008H12v-.008z"
            />
          </svg>
        </div>
        <h2 className="text-lg font-semibold text-[var(--color-text-primary)] mb-1">
          {pageName ? `${pageName} encountered an error` : "Something went wrong"}
        </h2>
        <p className="text-sm text-[var(--color-text-secondary)] mb-1">
          This section crashed unexpectedly. Other parts of the platform remain operational.
        </p>
        {error?.message && (
          <p className="text-xs font-mono text-[var(--color-text-muted)] mb-4 px-4 py-2 bg-[var(--color-surface-1)] rounded border border-[var(--color-surface-3)] break-all">
            {error.message}
          </p>
        )}
        <div className="flex items-center justify-center gap-3 mt-4">
          {onRetry && (
            <Button
              variant="outline"
              size="sm"
              onClick={onRetry}
              data-testid="error-retry-btn"
            >
              Try Again
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            onClick={() => navigate("/")}
            data-testid="error-home-btn"
          >
            Back to Dashboard
          </Button>
        </div>
      </div>
    </div>
  );
}
