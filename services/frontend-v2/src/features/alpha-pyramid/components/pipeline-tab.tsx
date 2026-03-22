import { Activity, Radio, Timer } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { usePipeline } from "../hooks";
import { cn } from "@/lib/utils";

function latencyColor(ms: number): string {
  if (ms < 50) return "text-[var(--color-profit)]";
  if (ms < 200) return "text-[var(--color-warn)]";
  return "text-[var(--color-loss)]";
}

function latencyLabel(ms: number): string {
  if (ms < 50) return "Healthy";
  if (ms < 200) return "Elevated";
  return "Critical";
}

function latencyDotColor(ms: number): string {
  if (ms < 50) return "bg-[var(--color-profit)]";
  if (ms < 200) return "bg-[var(--color-warn)]";
  return "bg-[var(--color-loss)]";
}

function latencyBg(ms: number): string {
  if (ms < 50) return "bg-[var(--color-profit)]/15 border-[var(--color-profit)]/30";
  if (ms < 200) return "bg-yellow-500/15 border-yellow-500/30";
  return "bg-red-500/15 border-red-500/30";
}

/** SVG circular progress ring */
function ProgressRing({ value, max, size = 48 }: { value: number; max: number; size?: number }) {
  const strokeWidth = 4;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const progress = Math.min(value / max, 1);
  const dashOffset = circumference * (1 - progress);

  return (
    <svg width={size} height={size} className="transform -rotate-90">
      {/* Background track */}
      <circle
        cx={size / 2}
        cy={size / 2}
        r={radius}
        fill="none"
        stroke="var(--color-surface-3)"
        strokeWidth={strokeWidth}
      />
      {/* Progress arc */}
      <circle
        cx={size / 2}
        cy={size / 2}
        r={radius}
        fill="none"
        stroke="var(--color-primary)"
        strokeWidth={strokeWidth}
        strokeLinecap="round"
        strokeDasharray={circumference}
        strokeDashoffset={dashOffset}
        style={{ transition: "stroke-dashoffset 0.6s ease", filter: "drop-shadow(0 0 3px var(--color-primary))" }}
      />
    </svg>
  );
}

export function PipelineTab() {
  const { data, isLoading, isError } = usePipeline();

  if (isLoading) return <LoadingSkeleton rows={3} />;
  if (isError || !data) return <EmptyState title="Pipeline data unavailable" description="Could not load signal pipeline status" />;

  return (
    <div className="pt-4">
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4" role="status" aria-live="polite">
        {/* Active Symbols — with progress ring */}
        <Card className="border border-[var(--color-border)] hover:border-[var(--color-primary)]/30 transition-colors duration-200 animate-fade-in">
          <CardContent className="p-4 space-y-3">
            <div className="flex items-center gap-2 text-[var(--color-text-secondary)]">
              <Radio size={16} className="text-[var(--color-primary)]" aria-hidden="true" />
              <p className="text-xs">Active Symbols</p>
            </div>
            <div className="flex items-center gap-4">
              <ProgressRing value={data.active_symbols} max={200} size={52} />
              <div>
                <p className="text-3xl font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
                  {data.active_symbols}
                </p>
                <p className="text-[10px] text-[var(--color-text-muted)]">
                  of 200 universe
                </p>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* Signals Today */}
        <Card
          className="border border-[var(--color-border)] hover:border-[var(--color-primary)]/30 transition-colors duration-200 animate-fade-in"
          style={{ animationDelay: "50ms" }}
        >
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

        {/* Avg Latency — with status dot and label */}
        <Card
          className={cn("border transition-colors duration-200 animate-fade-in", latencyBg(data.avg_latency_ms))}
          style={{ animationDelay: "100ms" }}
        >
          <CardContent className="p-4 space-y-2">
            <div className="flex items-center gap-2 text-[var(--color-text-secondary)]">
              <Timer size={16} className={latencyColor(data.avg_latency_ms)} aria-hidden="true" />
              <p className="text-xs">Avg Latency</p>
            </div>
            <p className={cn("text-3xl font-semibold font-mono tabular-nums", latencyColor(data.avg_latency_ms))}>
              {data.avg_latency_ms.toFixed(1)} ms
            </p>
            <div className="flex items-center gap-1.5">
              <span className={cn("inline-block w-2 h-2 rounded-full", latencyDotColor(data.avg_latency_ms))} />
              <p className={cn("text-xs font-medium", latencyColor(data.avg_latency_ms))}>
                {latencyLabel(data.avg_latency_ms)}
              </p>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
