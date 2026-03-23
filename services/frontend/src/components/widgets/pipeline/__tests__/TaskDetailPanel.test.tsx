import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TaskDetailPanel } from "../TaskDetailPanel";
import type { PipelineTaskRecord } from "@/hooks/queries/useSystem";
import type { TaskDefinition } from "../types";

// Mock motion/react for AnimatePresence
vi.mock("motion/react", () => ({
  AnimatePresence: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
  motion: {
    div: ({
      children,
      ...props
    }: React.ComponentProps<"div">) => <div {...props}>{children}</div>,
  },
}));

const MOCK_DEFINITION: TaskDefinition = {
  taskName: "worker.sync_instruments",
  label: "Instrument Sync",
  schedule: "08:30 IST",
  queue: "data",
  group: "pre_market",
  dependsOn: [],
};

const MOCK_RECORDS: PipelineTaskRecord[] = [
  {
    task_name: "worker.sync_instruments",
    task_id: "id-1",
    status: "SUCCESS",
    timestamp_ms: 1742803800000,
    duration_ms: 12400,
    result_summary: { instruments: 52341 },
    error: null,
    skip_reason: null,
  },
  {
    task_name: "worker.sync_instruments",
    task_id: "id-2",
    status: "FAILURE",
    timestamp_ms: 1742717400000,
    duration_ms: 5000,
    result_summary: {},
    error: "Timeout connecting to NSE",
    skip_reason: null,
  },
];

describe("TaskDetailPanel", () => {
  it("renders when definition is provided", () => {
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={MOCK_RECORDS}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByTestId("task-detail-panel")).toBeInTheDocument();
  });

  it("does not render when definition is null", () => {
    render(
      <TaskDetailPanel
        definition={null}
        records={[]}
        onClose={vi.fn()}
      />,
    );
    expect(screen.queryByTestId("task-detail-panel")).not.toBeInTheDocument();
  });

  it("shows task label and queue", () => {
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={MOCK_RECORDS}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByText("Instrument Sync")).toBeInTheDocument();
    expect(screen.getByText("data")).toBeInTheDocument();
  });

  it("shows schedule", () => {
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={MOCK_RECORDS}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByText("08:30 IST")).toBeInTheDocument();
  });

  it("renders run history table", () => {
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={MOCK_RECORDS}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByTestId("task-detail-table")).toBeInTheDocument();
    expect(screen.getByTestId("task-run-0")).toBeInTheDocument();
    expect(screen.getByTestId("task-run-1")).toBeInTheDocument();
  });

  it("shows error for failed record", () => {
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={MOCK_RECORDS}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByText("Timeout connecting to NSE")).toBeInTheDocument();
  });

  it("shows result summary for successful record", () => {
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={MOCK_RECORDS}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByText(/instruments: 52341/)).toBeInTheDocument();
  });

  it("calls onClose when close button is clicked", async () => {
    const onClose = vi.fn();
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={MOCK_RECORDS}
        onClose={onClose}
      />,
    );
    await userEvent.click(screen.getByTestId("task-detail-close"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("shows empty message with no records", () => {
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={[]}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByTestId("task-detail-empty")).toBeInTheDocument();
  });

  it("limits display to 5 most recent records", () => {
    const manyRecords: PipelineTaskRecord[] = Array.from({ length: 8 }, (_, i) => ({
      task_name: "worker.sync_instruments",
      task_id: `id-${i}`,
      status: "SUCCESS",
      timestamp_ms: 1742803800000 + i * 1000,
      duration_ms: 1000,
      result_summary: {},
      error: null,
      skip_reason: null,
    }));
    render(
      <TaskDetailPanel
        definition={MOCK_DEFINITION}
        records={manyRecords}
        onClose={vi.fn()}
      />,
    );
    expect(screen.getByTestId("task-run-0")).toBeInTheDocument();
    expect(screen.getByTestId("task-run-4")).toBeInTheDocument();
    expect(screen.queryByTestId("task-run-5")).not.toBeInTheDocument();
  });
});
