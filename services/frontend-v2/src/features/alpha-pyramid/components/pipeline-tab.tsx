import { Activity, Radio, Timer } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { usePipeline } from "../hooks";
import { cn } from "@/lib/utils";

function latencyColor(ms: number): string {
  if (ms < 50) return "text-[var(--color-profit)]";
  if (ms < 200) return "text-yellow-400";
  return "text-red-400";
}

function latencyBg(ms: number): string {
  if (ms < 50) return "bg-[var(--color-profit)]/15 border-[var(--color-profit)]/30";
  if (ms < 200) return "bg-yellow-500/15 border-yellow-500/30";
  return "bg-red-500/15 border-red-500/30";
}

export function PipelineTab() {
  const { data, isLoading, isError } = usePipeline();

  if (isLoading) return <LoadingSkeleton rows={3} />;
  if (isError || !data) return <EmptyState title="Pipeline data unavailable" description="Could not load signal pipeline status" />;

  return (
    <div className="pt-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4" role="status" aria-live="polite">
        {/* Active Symbols */}
        <Card>
          <CardContent className="p-4 space-y-2">
            <div className="flex items-center gap-2 text-[var(--color-text-secondary)]">
              <Radio size={16} className="text-[var(--color-primary)]" aria-hidden="true" />
              <p className="text-xs">Active Symbols</p>
            </div>
            <p className="text-3xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {data.active_symbols}
            </p>
            <div className="h-2 rounded-full bg-[var(--color-surface-2)] overflow-hidden">
              <div
                className="h-full rounded-full bg-[var(--color-primary)] transition-all"
                style={{ width: `${Math.min(100, (data.active_symbols / 200) * 100)}%` }}
              />
            </div>
            <p className="text-[10px] text-[var(--color-text-muted)]">
              of 200 universe
            </p>
          </CardContent>
        </Card>

        {/* Signals Today */}
        <Card>
          <CardContent className="p-4 space-y-2">
            <div className="flex items-center gap-2 text-[var(--color-text-secondary)]">
              <Activity size={16} className="text-[var(--color-primary)]" aria-hidden="true" />
              <p className="text-xs">Signals Today</p>
            </div>
            <p className="text-3xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {data.signals_today}
            </p>
          </CardContent>
        </Card>

        {/* Avg Latency */}
        <Card className={cn("border", latencyBg(data.avg_latency_ms))}>
          <CardContent className="p-4 space-y-2">
            <div className="flex items-center gap-2 text-[var(--color-text-secondary)]">
              <Timer size={16} className={latencyColor(data.avg_latency_ms)} aria-hidden="true" />
              <p className="text-xs">Avg Latency</p>
            </div>
            <p className={cn("text-3xl font-semibold font-mono tabular-nums", latencyColor(data.avg_latency_ms))}>
              {data.avg_latency_ms.toFixed(1)} ms
            </p>
            <p className="text-[10px] text-[var(--color-text-muted)]">
              {data.avg_latency_ms < 50 ? "Healthy" : data.avg_latency_ms < 200 ? "Elevated" : "Critical"}
            </p>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
