import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { TaskFeed } from "../TaskFeed";
import type { PipelineTaskRecord } from "@/hooks/queries/useSystem";

const MOCK_RECORDS: PipelineTaskRecord[] = [
  {
    task_name: "worker.sync_instruments",
    task_id: "id-1",
    status: "SUCCESS",
    timestamp_ms: 1742803800000,
    duration_ms: 12400,
    result_summary: {},
    error: null,
    skip_reason: null,
  },
  {
    task_name: "worker.health_check",
    task_id: "id-2",
    status: "FAILURE",
    timestamp_ms: 1742810400000,
    duration_ms: 1200,
    result_summary: {},
    error: "Connection refused",
    skip_reason: null,
  },
  {
    task_name: "worker.reconcile_intraday",
    task_id: "id-3",
    status: "SKIPPED",
    timestamp_ms: 1742811300000,
    duration_ms: 50,
    result_summary: {},
    error: null,
    skip_reason: "Holiday",
  },
];

describe("TaskFeed", () => {
  it("renders feed entries", () => {
    render(<TaskFeed records={MOCK_RECORDS} />);
    expect(screen.getByTestId("task-feed")).toBeInTheDocument();
    expect(screen.getByTestId("feed-entry-0")).toBeInTheDocument();
    expect(screen.getByTestId("feed-entry-1")).toBeInTheDocument();
    expect(screen.getByTestId("feed-entry-2")).toBeInTheDocument();
  });

  it("renders filter tabs with counts", () => {
    render(<TaskFeed records={MOCK_RECORDS} />);
    expect(screen.getByTestId("feed-filter-all")).toHaveTextContent("All (3)");
    expect(screen.getByTestId("feed-filter-completed")).toHaveTextContent("Done (1)");
    expect(screen.getByTestId("feed-filter-failed")).toHaveTextContent("Failed (1)");
    expect(screen.getByTestId("feed-filter-skipped")).toHaveTextContent("Skip (1)");
  });

  it("shows error message for failed tasks", () => {
    render(<TaskFeed records={MOCK_RECORDS} />);
    expect(screen.getByText("Connection refused")).toBeInTheDocument();
  });

  it("shows empty message with no records", () => {
    render(<TaskFeed records={[]} />);
    expect(screen.getByTestId("task-feed-empty")).toBeInTheDocument();
  });

  it("filters to completed only", async () => {
    render(<TaskFeed records={MOCK_RECORDS} />);
    await userEvent.click(screen.getByTestId("feed-filter-completed"));
    expect(screen.getByTestId("feed-entry-0")).toBeInTheDocument();
    expect(screen.queryByTestId("feed-entry-1")).not.toBeInTheDocument();
  });

  it("sorts entries by timestamp descending", () => {
    render(<TaskFeed records={MOCK_RECORDS} />);
    // Most recent timestamp is reconcile_intraday (1742811300000), so it should be first
    const entry0 = screen.getByTestId("feed-entry-0");
    // The reconcile task should be first since it has the highest timestamp
    expect(entry0).toHaveTextContent("Intraday Recon");
  });

  it("displays task labels from definitions", () => {
    render(<TaskFeed records={MOCK_RECORDS} />);
    expect(screen.getByText("Instrument Sync")).toBeInTheDocument();
    expect(screen.getByText("Health Check")).toBeInTheDocument();
    expect(screen.getByText("Intraday Recon")).toBeInTheDocument();
  });

  it("renders execution feed header", () => {
    render(<TaskFeed records={MOCK_RECORDS} />);
    expect(screen.getByText("Execution Feed")).toBeInTheDocument();
  });
});
