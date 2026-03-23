import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useKillSwitchStatus } from "@/hooks/queries/useRisk";
import { formatISTTime, formatTimeAgo } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface KillSwitchData {
  active?: boolean;
  last_triggered?: string | number;
  reason?: string;
  triggered_by?: string;
  history?: Array<{
    timestamp: string | number;
    reason: string;
    triggered_by?: string;
    action: "activated" | "deactivated";
  }>;
}

/**
 * KillSwitchPanel -- Emergency kill switch status card.
 *
 * Shows: current state (ACTIVE red / INACTIVE green), last triggered time + reason,
 * history of recent triggers.
 * Data from useKillSwitchStatus() (refreshed every 5s).
 */
export function KillSwitchPanel() {
  const { data, isLoading, error } = useKillSwitchStatus();

  if (isLoading) {
    return (
      <div className="p-4 space-y-3" data-testid="kill-switch-loading">
        <Skeleton className="h-8 w-32 mx-auto bg-[var(--color-surface-2)]" />
        <Skeleton className="h-4 w-48 bg-[var(--color-surface-2)]" />
        <Skeleton className="h-4 w-40 bg-[var(--color-surface-2)]" />
        <Skeleton className="h-20 w-full bg-[var(--color-surface-2)]" />
      </div>
    );
  }

  if (error && !data) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="kill-switch-error"
      >
        Failed to load kill switch status
      </div>
    );
  }

  const ks = data as KillSwitchData | undefined;
  const isActive = ks?.active ?? false;
  const lastTriggered = ks?.last_triggered;
  const reason = ks?.reason ?? "N/A";
  const triggeredBy = ks?.triggered_by;
  const history = ks?.history ?? [];

  return (
    <div className="p-4 h-full flex flex-col" data-testid="kill-switch-panel">
      {/* Status badge */}
      <div className="flex justify-center mb-4">
        <Badge
          className={cn("text-sm px-4 py-1.5 font-semibold tracking-wide")}
          style={{
            backgroundColor: isActive
              ? "rgba(255, 23, 68, 0.15)"
              : "rgba(0, 200, 83, 0.15)",
            color: isActive ? "var(--color-loss)" : "var(--color-profit)",
            borderColor: isActive ? "var(--color-loss)" : "var(--color-profit)",
            borderWidth: "1px",
          }}
          data-testid="kill-switch-status"
        >
          {isActive ? "KILL SWITCH ACTIVE" : "KILL SWITCH INACTIVE"}
        </Badge>
      </div>

      {/* Last triggered info */}
      {lastTriggered && (
        <div className="mb-3 px-2">
          <div className="flex items-center justify-between py-1">
            <span className="text-xs text-[var(--color-text-secondary)]">
              Last Triggered
            </span>
            <span className="font-mono text-xs text-[var(--color-text-primary)]" data-testid="kill-switch-last-time">
              {formatISTTime(lastTriggered)} ({formatTimeAgo(lastTriggered)})
            </span>
          </div>
          <div className="flex items-center justify-between py-1">
            <span className="text-xs text-[var(--color-text-secondary)]">
              Reason
            </span>
            <span className="text-xs text-[var(--color-text-primary)] max-w-[180px] truncate" data-testid="kill-switch-reason">
              {reason}
            </span>
          </div>
          {triggeredBy && (
            <div className="flex items-center justify-between py-1">
              <span className="text-xs text-[var(--color-text-secondary)]">
                Triggered By
              </span>
              <span className="text-xs text-[var(--color-text-primary)]">
                {triggeredBy}
              </span>
            </div>
          )}
        </div>
      )}

      {/* History */}
      {history.length > 0 && (
        <div className="flex-1 overflow-auto mt-2">
          <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wider mb-1.5 px-2">
            Recent History
          </p>
          <div className="space-y-1.5 px-2">
            {history.slice(0, 5).map((entry, idx) => (
              <div
                key={idx}
                className={cn(
                  "flex items-center justify-between py-1 px-2 rounded",
                  "bg-[var(--color-surface-2)]",
                )}
              >
                <div className="flex items-center gap-2">
                  <span
                    className={cn(
                      "w-1.5 h-1.5 rounded-full",
                      entry.action === "activated"
                        ? "bg-[var(--color-loss)]"
                        : "bg-[var(--color-profit)]",
                    )}
                  />
                  <span className="text-[10px] text-[var(--color-text-secondary)]">
                    {entry.reason}
                  </span>
                </div>
                <span className="font-mono text-[10px] text-[var(--color-text-muted)]">
                  {formatISTTime(entry.timestamp)}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* No trigger history */}
      {!lastTriggered && history.length === 0 && (
        <div className="flex-1 flex items-center justify-center">
          <p className="text-xs text-[var(--color-text-muted)]">
            No kill switch events recorded
          </p>
        </div>
      )}
    </div>
  );
}
