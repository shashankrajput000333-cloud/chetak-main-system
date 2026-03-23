/**
 * PipelineHealth — Summary card showing pipeline health metrics.
 *
 * Total tasks today, Completed, Failed, Skipped, Running.
 * Progress bar (completed/total). "Next scheduled" with countdown.
 */
import { cn } from "@/lib/utils";
import type { PipelineSummary } from "@/hooks/queries/useSystem";
import { STATUS_COLORS, TASK_DEFINITIONS } from "./types";

interface PipelineHealthProps {
  summary: PipelineSummary | undefined;
  isLoading: boolean;
}

/** Find the next scheduled task relative to the current IST time */
function getNextScheduled(): string | null {
  // Return the first cron-based task definition that has a fixed IST time
  const now = new Date();
  const istHours = (now.getUTCHours() + 5 + (now.getUTCMinutes() + 30 >= 60 ? 1 : 0)) % 24;
  const istMinutes = (now.getUTCMinutes() + 30) % 60;

  // Parse fixed-time tasks (those with "HH:MM IST" format)
  const fixedTimeTasks = TASK_DEFINITIONS
    .filter((t) => /^\d{2}:\d{2} IST$/.test(t.schedule))
    .map((t) => {
      const [h, m] = t.schedule.replace(" IST", "").split(":").map(Number);
      return { ...t, hour: h, minute: m };
    })
    .sort((a, b) => a.hour * 60 + a.minute - (b.hour * 60 + b.minute));

  const currentMinutes = istHours * 60 + istMinutes;
  const next = fixedTimeTasks.find((t) => t.hour * 60 + t.minute > currentMinutes);
  if (next) return `${next.label} at ${next.schedule}`;

  // If past all tasks, show first task of next day
  if (fixedTimeTasks.length > 0) {
    return `${fixedTimeTasks[0].label} at ${fixedTimeTasks[0].schedule} (tomorrow)`;
  }

  return null;
}

export function PipelineHealth({ summary, isLoading }: PipelineHealthProps) {
  if (isLoading || !summary) {
    return (
      <div
        className={cn(
          "rounded-lg border border-[var(--color-surface-3)]",
          "bg-[var(--color-surface-1)] px-4 py-3",
        )}
        data-testid="pipeline-health-loading"
      >
        <div className="h-4 w-32 bg-[var(--color-surface-2)] animate-pulse rounded" />
      </div>
    );
  }

  const total = summary.total || TASK_DEFINITIONS.length;
  const completed = summary.completed;
  const failed = summary.failed;
  const skipped = summary.skipped;
  const running = total - completed - failed - skipped - summary.revoked;
  const progressPercent = total > 0 ? Math.round((completed / total) * 100) : 0;
  const nextScheduled = getNextScheduled();

  return (
    <div
      className={cn(
        "rounded-lg border border-[var(--color-surface-3)]",
        "bg-[var(--color-surface-1)] px-4 py-3",
        "flex items-center gap-6 flex-wrap",
      )}
      data-testid="pipeline-health"
    >
      {/* Stat items */}
      <StatItem label="Total" value={total} color="var(--color-text-primary)" />
      <StatItem label="Completed" value={completed} color={STATUS_COLORS.completed} />
      <StatItem label="Failed" value={failed} color={STATUS_COLORS.failed} />
      <StatItem label="Skipped" value={skipped} color={STATUS_COLORS.skipped} />
      <StatItem label="Running" value={Math.max(0, running)} color={STATUS_COLORS.running} />

      {/* Progress bar */}
      <div className="flex items-center gap-2 flex-1 min-w-[120px]">
        <div className="h-1.5 flex-1 rounded-full bg-[var(--color-surface-3)] overflow-hidden">
          <div
            className="h-full rounded-full transition-all duration-300"
            style={{
              width: `${progressPercent}%`,
              backgroundColor: failed > 0 ? STATUS_COLORS.failed : STATUS_COLORS.completed,
            }}
            data-testid="pipeline-progress-bar"
          />
        </div>
        <span className="text-[10px] font-mono text-[var(--color-text-muted)] shrink-0">
          {progressPercent}%
        </span>
      </div>

      {/* Next scheduled */}
      {nextScheduled && (
        <div className="text-[10px] text-[var(--color-text-muted)] shrink-0" data-testid="pipeline-next">
          Next: {nextScheduled}
        </div>
      )}
    </div>
  );
}

function StatItem({
  label,
  value,
  color,
}: {
  label: string;
  value: number;
  color: string;
}) {
  return (
    <div className="flex flex-col items-center" data-testid={`health-stat-${label.toLowerCase()}`}>
      <span className="text-sm font-semibold font-mono" style={{ color }}>
        {value}
      </span>
      <span className="text-[10px] text-[var(--color-text-muted)]">{label}</span>
    </div>
  );
}
