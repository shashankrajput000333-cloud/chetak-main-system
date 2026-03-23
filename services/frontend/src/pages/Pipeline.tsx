/**
 * Pipeline Observatory — WP-7
 *
 * Interactive DAG showing all Celery tasks as nodes, their dependencies,
 * execution status, and detailed history. Powered by React Flow.
 *
 * Layout:
 * - Top: History slider (date picker) + Pipeline Health summary
 * - Center: PipelineDAG (70% width) + TaskFeed (30% right)
 * - Bottom: TaskDetailPanel (slides up on task click)
 */
import { useState, useCallback, useMemo } from "react";
import { usePipelineStatus } from "@/hooks/queries/useSystem";
import { Skeleton } from "@/components/ui/skeleton";
import {
  PipelineDAG,
  TaskFeed,
  TaskDetailPanel,
  HistorySlider,
  PipelineHealth,
  getTodayIST,
  TASK_DEFINITIONS,
} from "@/components/widgets/pipeline";
import type { PipelineTaskRecord } from "@/hooks/queries/useSystem";

export default function Pipeline() {
  const [selectedDate, setSelectedDate] = useState(getTodayIST);
  const [selectedTaskName, setSelectedTaskName] = useState<string | null>(null);

  const { data, isLoading } = usePipelineStatus(selectedDate);

  const records: PipelineTaskRecord[] = data?.tasks ?? [];

  // Find the task definition for the detail panel
  const selectedDefinition = useMemo(
    () =>
      selectedTaskName
        ? TASK_DEFINITIONS.find((d) => d.taskName === selectedTaskName) ?? null
        : null,
    [selectedTaskName],
  );

  // Get records matching the selected task
  const selectedTaskRecords = useMemo(
    () =>
      selectedTaskName
        ? records.filter((r) => r.task_name === selectedTaskName)
        : [],
    [records, selectedTaskName],
  );

  const handleTaskClick = useCallback((taskName: string) => {
    setSelectedTaskName((prev) => (prev === taskName ? null : taskName));
  }, []);

  const handleCloseDetail = useCallback(() => {
    setSelectedTaskName(null);
  }, []);

  return (
    <div
      className="flex flex-col h-full overflow-hidden"
      data-testid="page-pipeline"
    >
      {/* Page Header */}
      <div className="px-6 pt-4 pb-2 flex-shrink-0">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">
              Pipeline Observatory
            </h1>
            <p className="text-sm text-[var(--color-text-secondary)] mt-0.5">
              Celery task execution DAG, status monitoring, and execution history.
            </p>
          </div>
          <HistorySlider date={selectedDate} onDateChange={setSelectedDate} />
        </div>

        {/* Health Summary */}
        <PipelineHealth summary={data?.summary} isLoading={isLoading} />
      </div>

      {/* Main Content: DAG + Feed */}
      <div className="flex flex-1 min-h-0 px-6 pb-2 gap-3">
        {/* DAG (70%) */}
        <div className="flex-[7] min-w-0" data-testid="dag-container">
          {isLoading ? (
            <Skeleton className="h-full w-full bg-[var(--color-surface-2)] rounded-lg" />
          ) : (
            <PipelineDAG records={records} onTaskClick={handleTaskClick} />
          )}
        </div>

        {/* Task Feed (30%) */}
        <div
          className="flex-[3] min-w-[240px] max-w-[360px] rounded-lg overflow-hidden"
          data-testid="feed-container"
        >
          <TaskFeed records={records} />
        </div>
      </div>

      {/* Task Detail Panel (bottom sheet) */}
      <TaskDetailPanel
        definition={selectedDefinition}
        records={selectedTaskRecords}
        onClose={handleCloseDetail}
      />
    </div>
  );
}
