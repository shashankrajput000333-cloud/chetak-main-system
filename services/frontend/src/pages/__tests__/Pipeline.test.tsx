import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";

// Mock @xyflow/react before any imports that use it
vi.mock("@xyflow/react", () => ({
  ReactFlow: ({
    nodes,
    onNodeClick,
    children,
  }: {
    nodes: Array<{ id: string; data: Record<string, unknown> }>;
    onNodeClick?: (event: unknown, node: { id: string }) => void;
    children?: React.ReactNode;
  }) => (
    <div data-testid="mock-react-flow">
      {nodes?.map((n: { id: string; data: Record<string, unknown> }) => (
        <div
          key={n.id}
          data-testid={`task-node-${n.id}`}
          onClick={() => onNodeClick?.(null, { id: n.id })}
        >
          <span>{String(n.data.label)}</span>
          <span data-testid={`task-status-${n.id}`}>{String(n.data.status)}</span>
        </div>
      ))}
      {children}
    </div>
  ),
  ReactFlowProvider: ({ children }: { children: React.ReactNode }) => (
    <div>{children}</div>
  ),
  Handle: () => null,
  Position: { Left: "left", Right: "right", Top: "top", Bottom: "bottom" },
  useNodesState: vi.fn(),
  useEdgesState: vi.fn(),
  addEdge: vi.fn(),
}));

// Mock motion/react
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

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
  },
}));

// Mock usePipelineStatus hook
vi.mock("@/hooks/queries/useSystem", () => ({
  usePipelineStatus: vi.fn(),
}));

import { usePipelineStatus } from "@/hooks/queries/useSystem";
import Pipeline from "../Pipeline";

// ── Test data ──────────────────────────────────────────────

const MOCK_PIPELINE_RESPONSE = {
  date: "2026-03-24",
  tasks: [
    {
      task_name: "worker.sync_instruments",
      task_id: "abc-123",
      status: "SUCCESS",
      timestamp_ms: 1742803800000,
      duration_ms: 12400,
      result_summary: { instruments: 52341 },
      error: null,
      skip_reason: null,
    },
    {
      task_name: "worker.ensure_ml_ready",
      task_id: "abc-124",
      status: "SUCCESS",
      timestamp_ms: 1742802000000,
      duration_ms: 45200,
      result_summary: { models_ready: 7 },
      error: null,
      skip_reason: null,
    },
    {
      task_name: "worker.health_check",
      task_id: "abc-125",
      status: "FAILURE",
      timestamp_ms: 1742810400000,
      duration_ms: 1200,
      result_summary: {},
      error: "Redis connection timeout",
      skip_reason: null,
    },
    {
      task_name: "worker.aggregate_ohlcv_1m",
      task_id: "abc-126",
      status: "STARTED",
      timestamp_ms: 1742811000000,
      duration_ms: 0,
      result_summary: {},
      error: null,
      skip_reason: null,
    },
    {
      task_name: "worker.reconcile_intraday",
      task_id: "abc-127",
      status: "SKIPPED",
      timestamp_ms: 1742811300000,
      duration_ms: 100,
      result_summary: {},
      error: null,
      skip_reason: "Non-trading day",
    },
  ],
  summary: {
    total: 27,
    completed: 2,
    failed: 1,
    skipped: 1,
    revoked: 0,
  },
};

// ── Helpers ────────────────────────────────────────────────

function mockQuery(overrides: Record<string, unknown> = {}) {
  return {
    data: undefined,
    isLoading: false,
    error: null,
    refetch: vi.fn(),
    isError: false,
    isPending: false,
    isSuccess: false,
    isFetching: false,
    ...overrides,
  };
}

function renderPage() {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={["/pipeline"]}>
        <Pipeline />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

// ── Setup ──────────────────────────────────────────────────

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(usePipelineStatus).mockReturnValue(
    mockQuery({
      data: MOCK_PIPELINE_RESPONSE,
      isLoading: false,
      isSuccess: true,
    }) as ReturnType<typeof usePipelineStatus>,
  );
});

// ── Tests ──────────────────────────────────────────────────

describe("Pipeline Page", () => {
  it("renders page with data-testid", () => {
    renderPage();
    expect(screen.getByTestId("page-pipeline")).toBeInTheDocument();
  });

  it("renders page title and description", () => {
    renderPage();
    expect(screen.getByText("Pipeline Observatory")).toBeInTheDocument();
    expect(
      screen.getByText(/Celery task execution DAG · Status monitoring/),
    ).toBeInTheDocument();
  });

  it("renders pipeline health summary", () => {
    renderPage();
    expect(screen.getByTestId("pipeline-health")).toBeInTheDocument();
  });

  it("shows correct summary counts", () => {
    renderPage();
    expect(screen.getByTestId("health-stat-total")).toHaveTextContent("27");
    expect(screen.getByTestId("health-stat-completed")).toHaveTextContent("2");
    expect(screen.getByTestId("health-stat-failed")).toHaveTextContent("1");
    expect(screen.getByTestId("health-stat-skipped")).toHaveTextContent("1");
  });

  it("renders progress bar", () => {
    renderPage();
    expect(screen.getByTestId("pipeline-progress-bar")).toBeInTheDocument();
  });

  it("renders history slider (date picker)", () => {
    renderPage();
    expect(screen.getByTestId("history-slider")).toBeInTheDocument();
    expect(screen.getByTestId("history-date-input")).toBeInTheDocument();
    expect(screen.getByTestId("history-prev")).toBeInTheDocument();
    expect(screen.getByTestId("history-next")).toBeInTheDocument();
  });

  it("renders DAG container", () => {
    renderPage();
    expect(screen.getByTestId("dag-container")).toBeInTheDocument();
  });

  it("renders task feed container", () => {
    renderPage();
    expect(screen.getByTestId("feed-container")).toBeInTheDocument();
    expect(screen.getByTestId("task-feed")).toBeInTheDocument();
  });

  it("renders the React Flow DAG with task nodes", () => {
    renderPage();
    expect(screen.getByTestId("mock-react-flow")).toBeInTheDocument();
    expect(screen.getByTestId("task-node-worker.sync_instruments")).toBeInTheDocument();
    expect(screen.getByTestId("task-node-worker.ensure_ml_ready")).toBeInTheDocument();
  });
});

describe("Pipeline DAG - Task Node Status", () => {
  it("shows completed status for successful tasks", () => {
    renderPage();
    expect(
      screen.getByTestId("task-status-worker.sync_instruments"),
    ).toHaveTextContent("completed");
  });

  it("shows failed status for failed tasks", () => {
    renderPage();
    expect(
      screen.getByTestId("task-status-worker.health_check"),
    ).toHaveTextContent("failed");
  });

  it("shows running status for started tasks", () => {
    renderPage();
    expect(
      screen.getByTestId("task-status-worker.aggregate_ohlcv_1m"),
    ).toHaveTextContent("running");
  });

  it("shows skipped status for skipped tasks", () => {
    renderPage();
    expect(
      screen.getByTestId("task-status-worker.reconcile_intraday"),
    ).toHaveTextContent("skipped");
  });

  it("shows pending for tasks with no records", () => {
    renderPage();
    expect(
      screen.getByTestId("task-status-worker.eod_settlement"),
    ).toHaveTextContent("pending");
  });
});

describe("Pipeline - Task Detail Panel", () => {
  it("opens detail panel when clicking a task node", async () => {
    renderPage();
    const node = screen.getByTestId("task-node-worker.sync_instruments");
    await userEvent.click(node);
    expect(screen.getByTestId("task-detail-panel")).toBeInTheDocument();
  });

  it("shows task label in detail panel header", async () => {
    renderPage();
    await userEvent.click(
      screen.getByTestId("task-node-worker.sync_instruments"),
    );
    const panel = screen.getByTestId("task-detail-panel");
    // Task label appears in both the DAG node and the detail panel
    expect(panel).toHaveTextContent("Instrument Sync");
  });

  it("shows execution record table in detail panel", async () => {
    renderPage();
    await userEvent.click(
      screen.getByTestId("task-node-worker.sync_instruments"),
    );
    expect(screen.getByTestId("task-detail-table")).toBeInTheDocument();
    expect(screen.getByTestId("task-run-0")).toBeInTheDocument();
  });

  it("closes detail panel via close button", async () => {
    renderPage();
    await userEvent.click(
      screen.getByTestId("task-node-worker.sync_instruments"),
    );
    expect(screen.getByTestId("task-detail-panel")).toBeInTheDocument();

    await userEvent.click(screen.getByTestId("task-detail-close"));
    expect(screen.queryByTestId("task-detail-panel")).not.toBeInTheDocument();
  });

  it("shows empty message when task has no records", async () => {
    renderPage();
    await userEvent.click(
      screen.getByTestId("task-node-worker.eod_settlement"),
    );
    expect(screen.getByTestId("task-detail-empty")).toBeInTheDocument();
  });

  it("shows error message for failed task in detail panel", async () => {
    renderPage();
    await userEvent.click(
      screen.getByTestId("task-node-worker.health_check"),
    );
    const panel = screen.getByTestId("task-detail-panel");
    // Error text appears in both the feed and the detail panel
    expect(panel).toHaveTextContent("Redis connection timeout");
  });

  it("shows skip reason for skipped task in detail panel", async () => {
    renderPage();
    await userEvent.click(
      screen.getByTestId("task-node-worker.reconcile_intraday"),
    );
    expect(screen.getByText("Non-trading day")).toBeInTheDocument();
  });
});

describe("Pipeline - Task Feed", () => {
  it("renders feed with execution entries", () => {
    renderPage();
    expect(screen.getByTestId("task-feed")).toBeInTheDocument();
    expect(screen.getByTestId("feed-entry-0")).toBeInTheDocument();
    expect(screen.getByTestId("feed-entry-4")).toBeInTheDocument();
  });

  it("renders filter tabs", () => {
    renderPage();
    expect(screen.getByTestId("feed-filter-all")).toBeInTheDocument();
    expect(screen.getByTestId("feed-filter-completed")).toBeInTheDocument();
    expect(screen.getByTestId("feed-filter-failed")).toBeInTheDocument();
    expect(screen.getByTestId("feed-filter-skipped")).toBeInTheDocument();
  });

  it("shows correct counts in filter tabs", () => {
    renderPage();
    expect(screen.getByTestId("feed-filter-all")).toHaveTextContent("All (5)");
    expect(screen.getByTestId("feed-filter-completed")).toHaveTextContent("Done (2)");
    expect(screen.getByTestId("feed-filter-failed")).toHaveTextContent("Failed (1)");
    expect(screen.getByTestId("feed-filter-skipped")).toHaveTextContent("Skip (1)");
  });

  it("filters to only completed tasks", async () => {
    renderPage();
    await userEvent.click(screen.getByTestId("feed-filter-completed"));
    expect(screen.getByTestId("feed-entry-0")).toBeInTheDocument();
    expect(screen.getByTestId("feed-entry-1")).toBeInTheDocument();
    expect(screen.queryByTestId("feed-entry-2")).not.toBeInTheDocument();
  });

  it("filters to only failed tasks", async () => {
    renderPage();
    await userEvent.click(screen.getByTestId("feed-filter-failed"));
    expect(screen.getByTestId("feed-entry-0")).toBeInTheDocument();
    expect(screen.queryByTestId("feed-entry-1")).not.toBeInTheDocument();
  });

  it("shows error in feed for failed tasks", () => {
    renderPage();
    expect(screen.getByText("Redis connection timeout")).toBeInTheDocument();
  });
});

describe("Pipeline - History Slider", () => {
  it("calls usePipelineStatus on render", () => {
    renderPage();
    expect(usePipelineStatus).toHaveBeenCalled();
  });

  it("renders date input with a date value", () => {
    renderPage();
    const input = screen.getByTestId("history-date-input");
    expect(input).toBeInTheDocument();
    expect((input as HTMLInputElement).value).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });

  it("changes date when prev button is clicked", async () => {
    renderPage();
    const prevBtn = screen.getByTestId("history-prev");
    await userEvent.click(prevBtn);
    // After clicking, usePipelineStatus should be re-invoked with new date
    expect(usePipelineStatus).toHaveBeenCalledTimes(2);
  });
});

describe("Pipeline - Loading State", () => {
  it("shows skeleton while loading", () => {
    vi.mocked(usePipelineStatus).mockReturnValue(
      mockQuery({ isLoading: true }) as ReturnType<typeof usePipelineStatus>,
    );
    renderPage();
    expect(screen.getByTestId("pipeline-health-loading")).toBeInTheDocument();
  });
});

describe("Pipeline - Empty State", () => {
  it("renders DAG with all pending nodes when no records", () => {
    vi.mocked(usePipelineStatus).mockReturnValue(
      mockQuery({
        data: {
          date: "2026-03-24",
          tasks: [],
          summary: { total: 0, completed: 0, failed: 0, skipped: 0, revoked: 0 },
        },
        isLoading: false,
        isSuccess: true,
      }) as ReturnType<typeof usePipelineStatus>,
    );
    renderPage();
    expect(
      screen.getByTestId("task-status-worker.eod_settlement"),
    ).toHaveTextContent("pending");
    expect(
      screen.getByTestId("task-status-worker.sync_instruments"),
    ).toHaveTextContent("pending");
  });

  it("shows empty feed message when no records", () => {
    vi.mocked(usePipelineStatus).mockReturnValue(
      mockQuery({
        data: {
          date: "2026-03-24",
          tasks: [],
          summary: { total: 0, completed: 0, failed: 0, skipped: 0, revoked: 0 },
        },
        isLoading: false,
        isSuccess: true,
      }) as ReturnType<typeof usePipelineStatus>,
    );
    renderPage();
    expect(screen.getByTestId("task-feed-empty")).toBeInTheDocument();
  });
});
