import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useSystemHealth } from "@/hooks/queries/useSystem";
import { useRiskMetrics } from "@/hooks/queries/useRisk";
import { formatTimeAgo, formatDuration } from "@/lib/formatters";
import { secondsToMarketClose } from "@/lib/constants";
import { cn } from "@/lib/utils";

interface StatusItemProps {
  label: string;
  children: React.ReactNode;
}

function StatusItem({ label, children }: StatusItemProps) {
  return (
    <div className="flex items-center gap-2 px-3 py-1.5">
      <span className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wider whitespace-nowrap">
        {label}
      </span>
      {children}
    </div>
  );
}

function StatusDot({
  ok,
  className,
}: {
  ok: boolean;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "w-1.5 h-1.5 rounded-full shrink-0",
        ok ? "bg-[var(--color-profit)]" : "bg-[var(--color-loss)]",
        className,
      )}
    />
  );
}

interface SystemHealthData {
  engine?: { status?: string; phase?: string };
  oms?: { heartbeat_age_ms?: number; status?: string };
  broker?: { connected?: boolean; name?: string };
  ml?: { champion_model?: string; accuracy?: number };
  strategies?: { active?: number; total?: number };
}

/**
 * SystemStatus — Compact horizontal strip of system health indicators.
 * Data from useSystemHealth() + useRiskMetrics().
 */
export function SystemStatus() {
  const { data: healthData, isLoading: healthLoading } = useSystemHealth();
  const { data: riskData, isLoading: riskLoading } = useRiskMetrics();

  const isLoading = healthLoading || riskLoading;

  if (isLoading) {
    return (
      <div
        className="flex items-center gap-3 p-2 overflow-x-auto"
        data-testid="system-status-loading"
      >
        {Array.from({ length: 5 }).map((_, i) => (
          <Skeleton key={i} className="h-6 w-24 bg-[var(--color-surface-2)]" />
        ))}
      </div>
    );
  }

  const health = (healthData ?? {}) as SystemHealthData;
  const risk = (riskData ?? {}) as Record<string, unknown>;

  const engineStatus = health.engine?.status ?? health.engine?.phase ?? "unknown";
  const engineOk =
    engineStatus === "running" ||
    engineStatus === "open" ||
    engineStatus === "pre_market" ||
    engineStatus === "post_market";

  const omsHeartbeatMs = health.oms?.heartbeat_age_ms;
  const omsOk = omsHeartbeatMs !== undefined && omsHeartbeatMs < 10_000;

  const brokerConnected = health.broker?.connected ?? false;
  const brokerName = health.broker?.name ?? "Broker";

  const championModel = health.ml?.champion_model ?? (risk.champion_model as string | undefined) ?? "--";
  const mlAccuracy = health.ml?.accuracy ?? (risk.ml_accuracy as number | undefined);

  const activeStrats = health.strategies?.active ?? (risk.active_strategies as number | undefined) ?? 0;
  const totalStrats = health.strategies?.total ?? (risk.total_strategies as number | undefined) ?? 0;

  const secsToClose = secondsToMarketClose();

  const errorState = !healthData && !riskData;
  if (errorState) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="system-status-error"
      >
        Failed to load system status
      </div>
    );
  }

  return (
    <div
      className="flex items-center flex-wrap gap-1 overflow-x-auto h-full"
      data-testid="system-status"
    >
      <StatusItem label="Engine">
        <StatusDot ok={engineOk} />
        <Badge
          className={cn(
            "text-[10px] px-1.5 py-0",
            engineOk
              ? "bg-[var(--color-profit)] text-white"
              : "bg-[var(--color-loss)] text-white",
          )}
        >
          {engineStatus.replace(/_/g, " ").toUpperCase()}
        </Badge>
      </StatusItem>

      <StatusItem label="OMS">
        <StatusDot ok={omsOk} />
        <span className="font-mono text-xs text-[var(--color-text-primary)]">
          {omsHeartbeatMs !== undefined
            ? formatTimeAgo(Date.now() - omsHeartbeatMs)
            : "--"}
        </span>
      </StatusItem>

      <StatusItem label={brokerName}>
        <StatusDot ok={brokerConnected} />
        <span className="text-xs text-[var(--color-text-primary)]">
          {brokerConnected ? "Connected" : "Disconnected"}
        </span>
      </StatusItem>

      <StatusItem label="ML">
        <span className="font-mono text-xs text-[var(--color-text-primary)] truncate max-w-[80px]">
          {championModel}
        </span>
        {mlAccuracy !== undefined && (
          <span className="font-mono text-[10px] text-[var(--color-text-secondary)]">
            {(mlAccuracy * 100).toFixed(1)}%
          </span>
        )}
      </StatusItem>

      <StatusItem label="Strategies">
        <span className="font-mono text-xs text-[var(--color-text-primary)]">
          {activeStrats}/{totalStrats} active
        </span>
      </StatusItem>

      {secsToClose > 0 && (
        <StatusItem label="Market Close">
          <span className="font-mono text-xs text-[var(--color-warn)]">
            {formatDuration(secsToClose)}
          </span>
        </StatusItem>
      )}
    </div>
  );
}
