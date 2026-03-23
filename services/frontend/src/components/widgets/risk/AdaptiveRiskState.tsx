import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useRiskMetrics } from "@/hooks/queries/useRisk";
import { cn } from "@/lib/utils";

type RiskState = "RELAXED" | "NORMAL" | "CAUTIOUS" | "DEFENSIVE";

interface AdaptiveRiskData {
  risk_state?: RiskState;
  risk_transitions?: {
    from_relaxed?: string;
    from_normal?: string;
    from_cautious?: string;
    from_defensive?: string;
  };
}

const RISK_STATES: {
  id: RiskState;
  label: string;
  color: string;
  bg: string;
  description: string;
}[] = [
  {
    id: "RELAXED",
    label: "Relaxed",
    color: "#00c853",
    bg: "rgba(0, 200, 83, 0.15)",
    description: "Full position sizing, all strategies active",
  },
  {
    id: "NORMAL",
    label: "Normal",
    color: "#6366f1",
    bg: "rgba(99, 102, 241, 0.15)",
    description: "Standard risk limits, normal operations",
  },
  {
    id: "CAUTIOUS",
    label: "Cautious",
    color: "#f59e0b",
    bg: "rgba(245, 158, 11, 0.15)",
    description: "Reduced position sizes, tighter stops",
  },
  {
    id: "DEFENSIVE",
    label: "Defensive",
    color: "#ff1744",
    bg: "rgba(255, 23, 68, 0.15)",
    description: "Minimal exposure, exit-only mode",
  },
];

function getStateIndex(state: RiskState): number {
  return RISK_STATES.findIndex((s) => s.id === state);
}

/**
 * AdaptiveRiskState -- 4-state risk manager visualization.
 *
 * States: RELAXED -> NORMAL -> CAUTIOUS -> DEFENSIVE
 * Highlights current state, shows transition conditions.
 * Data from useRiskMetrics() (refreshed every 5s).
 */
export function AdaptiveRiskState() {
  const { data, isLoading, error } = useRiskMetrics();

  if (isLoading) {
    return (
      <div className="p-4 space-y-3" data-testid="adaptive-risk-loading">
        <Skeleton className="h-8 w-40 mx-auto bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
      </div>
    );
  }

  if (error && !data) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="adaptive-risk-error"
      >
        Failed to load risk state
      </div>
    );
  }

  const metrics = data as AdaptiveRiskData | undefined;
  const currentState = metrics?.risk_state ?? "NORMAL";
  const currentIdx = getStateIndex(currentState);

  return (
    <div className="p-4 h-full flex flex-col" data-testid="adaptive-risk-state">
      {/* State flow */}
      <div className="space-y-2">
        {RISK_STATES.map((state, idx) => {
          const isCurrent = state.id === currentState;
          const isPast = idx < currentIdx;

          return (
            <div
              key={state.id}
              className={cn(
                "flex items-center gap-3 px-3 py-2 rounded-lg transition-all duration-200",
                isCurrent && "ring-1",
              )}
              style={{
                backgroundColor: isCurrent ? state.bg : "transparent",
                borderColor: isCurrent ? state.color : "transparent",
                // ring-color is controlled via Tailwind ring-1 class + CSS var
                ...(isCurrent ? { "--tw-ring-color": state.color } as React.CSSProperties : {}),
              }}
              data-testid={`risk-state-${state.id.toLowerCase()}`}
            >
              {/* State indicator */}
              <div className="flex flex-col items-center gap-0.5">
                <div
                  className={cn(
                    "w-3 h-3 rounded-full border-2 transition-all",
                    isCurrent && "scale-125",
                  )}
                  style={{
                    borderColor: state.color,
                    backgroundColor: isCurrent || isPast
                      ? state.color
                      : "transparent",
                  }}
                />
                {idx < RISK_STATES.length - 1 && (
                  <div
                    className="w-px h-3"
                    style={{
                      backgroundColor:
                        idx < currentIdx
                          ? state.color
                          : "var(--color-surface-3)",
                    }}
                  />
                )}
              </div>

              {/* State info */}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      "text-sm font-medium",
                      isCurrent
                        ? "text-[var(--color-text-primary)]"
                        : "text-[var(--color-text-muted)]",
                    )}
                  >
                    {state.label}
                  </span>
                  {isCurrent && (
                    <Badge
                      className="text-[9px] px-1.5 py-0"
                      style={{
                        backgroundColor: state.bg,
                        color: state.color,
                        borderColor: state.color,
                        borderWidth: "1px",
                      }}
                      data-testid="risk-state-active-badge"
                    >
                      ACTIVE
                    </Badge>
                  )}
                </div>
                <p
                  className={cn(
                    "text-[10px] mt-0.5",
                    isCurrent
                      ? "text-[var(--color-text-secondary)]"
                      : "text-[var(--color-text-muted)]",
                  )}
                >
                  {state.description}
                </p>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
