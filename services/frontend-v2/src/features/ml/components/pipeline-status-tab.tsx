import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  Brain,
  CheckCircle,
  Clock,
  Loader2,
  XCircle,
} from "lucide-react";
import { mlApi } from "@/api/endpoints/ml";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatTimeAgo, formatPercent } from "@/lib/formatters";
import type { ComponentStatus } from "@/types/ml";

const COMPONENT_META: Record<string, { label: string; icon: React.ReactNode }> = {
  anomaly_detector: {
    label: "Anomaly Detector",
    icon: <AlertTriangle size={16} className="text-[var(--color-warn)]" />,
  },
  drift_monitor: {
    label: "Drift Monitor",
    icon: <Activity size={16} className="text-[var(--color-info)]" />,
  },
  model_server: {
    label: "Model Server",
    icon: <Brain size={16} className="text-[var(--color-primary)]" />,
  },
};

function ComponentCard({
  name,
  status,
}: {
  name: string;
  status: ComponentStatus;
}) {
  const meta = COMPONENT_META[name] ?? {
    label: name,
    icon: <Activity size={16} />,
  };

  return (
    <Card>
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center justify-between">
          <span className="flex items-center gap-2">
            {meta.icon}
            {meta.label}
          </span>
          {status.active ? (
            <Badge className="bg-[var(--color-profit)]/15 text-[var(--color-profit)] border-[var(--color-profit)]/30">
              <CheckCircle size={12} className="mr-1" />
              Active
            </Badge>
          ) : (
            <Badge variant="secondary" className="text-[var(--color-text-muted)]">
              <XCircle size={12} className="mr-1" />
              Inactive
            </Badge>
          )}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {status.last_run && (
          <div className="flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)]">
            <Clock size={12} />
            Last run: {formatTimeAgo(status.last_run)}
          </div>
        )}
        {Object.keys(status.metrics).length > 0 && (
          <div className="grid grid-cols-2 gap-2">
            {Object.entries(status.metrics).map(([key, value]) => (
              <div
                key={key}
                className="rounded-md bg-[var(--color-surface-2)] px-2.5 py-1.5"
              >
                <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wider">
                  {key.replace(/_/g, " ")}
                </p>
                <p className="text-sm font-mono text-[var(--color-text-primary)]">
                  {typeof value === "number" && value < 1 && value > -1
                    ? formatPercent(value * 100)
                    : String(value)}
                </p>
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function TrainingStatusCard() {
  const { data: training, isLoading } = useQuery({
    queryKey: ["ml-training-status"],
    queryFn: () => mlApi.getTrainingStatus().then((r) => r.data),
    refetchInterval: 10_000,
  });

  if (isLoading) return <LoadingSkeleton rows={3} />;
  if (!training)
    return (
      <EmptyState
        title="No training data"
        description="Training pipeline has not run yet"
      />
    );

  const progressPct = Math.min(100, Math.max(0, training.progress_pct));

  return (
    <Card>
      <CardHeader className="py-3">
        <CardTitle className="text-sm font-medium flex items-center gap-2">
          <Loader2
            size={16}
            className={
              training.stage === "idle"
                ? "text-[var(--color-text-muted)]"
                : "text-[var(--color-primary)] animate-spin"
            }
          />
          Training Pipeline
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="flex items-center justify-between text-xs">
          <span className="text-[var(--color-text-secondary)]">
            Stage:{" "}
            <span className="font-medium text-[var(--color-text-primary)] capitalize">
              {training.stage}
            </span>
          </span>
          <span className="font-mono text-[var(--color-text-primary)]">
            {progressPct.toFixed(0)}%
          </span>
        </div>
        <div className="h-2 rounded-full bg-[var(--color-surface-2)] overflow-hidden">
          <div
            className="h-full rounded-full bg-[var(--color-primary)] transition-all duration-500"
            style={{ width: `${progressPct}%` }}
          />
        </div>
        <div className="grid grid-cols-2 gap-3 text-xs text-[var(--color-text-secondary)]">
          {training.current_strategy && (
            <div>
              Current strategy:{" "}
              <span className="text-[var(--color-text-primary)] font-mono">
                {training.current_strategy}
              </span>
            </div>
          )}
          {training.last_completed && (
            <div>
              Last completed:{" "}
              <span className="text-[var(--color-text-primary)]">
                {formatTimeAgo(training.last_completed)}
              </span>
            </div>
          )}
          {training.next_scheduled && (
            <div>
              Next scheduled:{" "}
              <span className="text-[var(--color-text-primary)]">
                {formatTimeAgo(training.next_scheduled)}
              </span>
            </div>
          )}
        </div>
      </CardContent>
    </Card>
  );
}

export function PipelineStatusTab() {
  const {
    data: status,
    isLoading,
    isError,
  } = useQuery({
    queryKey: ["ml-status"],
    queryFn: () => mlApi.getStatus().then((r) => r.data),
    refetchInterval: 15_000,
  });

  if (isLoading) return <LoadingSkeleton rows={4} />;
  if (isError || !status)
    return (
      <EmptyState
        icon={<Brain size={32} />}
        title="ML pipeline unavailable"
        description="Could not connect to the ML status endpoint"
      />
    );

  const components: [string, ComponentStatus][] = [
    ["anomaly_detector", status.anomaly_detector],
    ["drift_monitor", status.drift_monitor],
    ["model_server", status.model_server],
  ];

  return (
    <div className="space-y-4 pt-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {components.map(([name, cs]) => (
          <ComponentCard key={name} name={name} status={cs} />
        ))}
      </div>
      <TrainingStatusCard />
    </div>
  );
}
