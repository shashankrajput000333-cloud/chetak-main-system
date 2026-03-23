import { cn } from "@/lib/utils";

interface ConfidenceIntervalProps {
  /** Point estimate */
  value: number;
  /** Lower bound of the interval */
  lower: number;
  /** Upper bound of the interval */
  upper: number;
  /** Confidence level (default 95) */
  confidence?: number;
  /** Optional label displayed before the value */
  label?: string;
  /** Custom number formatter */
  format?: (n: number) => string;
  className?: string;
}

const defaultFormat = (n: number): string => n.toFixed(2);

/**
 * Displays a point estimate with confidence interval.
 *
 * Example output: "0.75 [0.62 - 0.88] 95% CI"
 * Also renders a small inline SVG bar showing where the point estimate
 * falls within the interval.
 */
export function ConfidenceInterval({
  value,
  lower,
  upper,
  confidence = 95,
  label,
  format = defaultFormat,
  className,
}: ConfidenceIntervalProps) {
  // Calculate where the point estimate sits within the interval (0..1)
  const range = upper - lower;
  const position = range > 0 ? Math.max(0, Math.min(1, (value - lower) / range)) : 0.5;

  return (
    <div
      className={cn("inline-flex flex-col gap-1", className)}
      data-testid="confidence-interval"
    >
      <div className="flex items-center gap-1.5 text-sm">
        {label && (
          <span className="text-muted-foreground">{label}</span>
        )}
        <span className="font-mono-price font-semibold tabular-nums">
          {format(value)}
        </span>
        <span className="text-muted-foreground font-mono-price text-xs tabular-nums">
          [{format(lower)} &ndash; {format(upper)}]
        </span>
        <span className="text-muted-foreground text-xs">
          {confidence}% CI
        </span>
      </div>

      {/* Inline interval bar */}
      <svg
        width="100%"
        height="8"
        viewBox="0 0 120 8"
        className="max-w-[180px]"
        aria-hidden="true"
      >
        {/* Background track */}
        <rect x="0" y="2" width="120" height="4" rx="2" className="fill-muted" />
        {/* Interval range */}
        <rect x="10" y="2" width="100" height="4" rx="2" className="fill-primary/30" />
        {/* Point estimate marker */}
        <circle
          cx={10 + position * 100}
          cy="4"
          r="3.5"
          className="fill-primary"
        />
      </svg>
    </div>
  );
}
