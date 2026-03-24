import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useSystemHealth } from "@/hooks/queries/useSystem";
import { useRiskMetrics } from "@/hooks/queries/useRisk";
import { formatDuration } from "@/lib/formatters";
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
  overall?: string;
  database?: { connected?: boolean; pool_size?: number; pool_free?: number };
  redis?: { connected?: boolean; used_memory_mb?: number };
  kafka?: { connected?: boolean; consumer_lag?: number };
  celery?: { workers?: number; active_tasks?: number; queued_tasks?: number };
  containers?: Array<{ name?: string; codename?: string; status?: string; port?: number }>;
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

  const overallOk = health.overall === "healthy" || health.overall === "ok";
  const dbOk = health.database?.connected ?? false;
  const redisOk = health.redis?.connected ?? false;
  const kafkaOk = health.kafka?.connected ?? false;
  const celeryWorkers = health.celery?.workers ?? 0;

  // Regime from risk metrics
  const regime = (risk.regime as string | undefined) ?? "unknown";
  const killSwitchActive = (risk.kill_switch_active as boolean | undefined) ?? false;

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
      <StatusItem label="Platform">
        <StatusDot ok={overallOk} />
        <Badge
          className={cn(
            "text-[10px] px-1.5 py-0",
            overallOk
              ? "bg-[var(--color-profit)] text-white"
              : "bg-[var(--color-loss)] text-white",
          )}
        >
          {(health.overall ?? "UNKNOWN").toUpperCase()}
        </Badge>
      </StatusItem>

      <StatusItem label="Database">
        <StatusDot ok={dbOk} />
        <span className="font-mono text-xs text-[var(--color-text-primary)]">
          {dbOk ? `Pool ${health.database?.pool_size ?? 0}` : "Down"}
        </span>
      </StatusItem>

      <StatusItem label="Redis">
        <StatusDot ok={redisOk} />
        <span className="font-mono text-xs text-[var(--color-text-primary)]">
          {redisOk ? `${health.redis?.used_memory_mb?.toFixed(0) ?? 0}MB` : "Down"}
        </span>
      </StatusItem>

      <StatusItem label="Kafka">
        <StatusDot ok={kafkaOk} />
      </StatusItem>

      <StatusItem label="Workers">
        <StatusDot ok={celeryWorkers > 0} />
        <span className="font-mono text-xs text-[var(--color-text-primary)]">
          {celeryWorkers}
        </span>
      </StatusItem>

      <StatusItem label="Regime">
        <Badge
          className={cn(
            "text-[10px] px-1.5 py-0",
            regime === "TRENDING" ? "bg-[var(--color-profit)] text-white"
              : regime === "VOLATILE" ? "bg-[var(--color-warn)] text-black"
              : "bg-[var(--color-surface-3)] text-[var(--color-text-primary)]",
          )}
        >
          {regime.toUpperCase()}
        </Badge>
      </StatusItem>

      {killSwitchActive && (
        <StatusItem label="Kill Switch">
          <Badge className="text-[10px] px-1.5 py-0 bg-[var(--color-loss)] text-white">
            ACTIVE
          </Badge>
        </StatusItem>
      )}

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
