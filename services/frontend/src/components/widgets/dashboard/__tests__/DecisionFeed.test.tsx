import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent } from "@/test/test-utils";
import { DecisionFeed } from "../DecisionFeed";

vi.mock("@/hooks/useWebSocket", () => ({
  useWebSocket: vi.fn(),
}));

// Mock radix ScrollArea to avoid DOM complexities
vi.mock("@/components/ui/scroll-area", () => ({
  ScrollArea: ({ children, ...props }: { children: React.ReactNode }) => (
    <div data-slot="scroll-area-viewport" {...props}>
      {children}
    </div>
  ),
  ScrollBar: () => null,
}));

import { useWebSocket } from "@/hooks/useWebSocket";
const mockWs = vi.mocked(useWebSocket);

beforeEach(() => {
  vi.clearAllMocks();
});

describe("DecisionFeed", () => {
  it("renders empty state when disconnected", () => {
    mockWs.mockReturnValue({
      data: null,
      isConnected: false,
      subscribe: vi.fn(),
      unsubscribe: vi.fn(),
    });

    renderWithProviders(<DecisionFeed />);
    expect(screen.getByTestId("decision-feed-empty")).toBeInTheDocument();
    expect(screen.getByText("Waiting for decisions...")).toBeInTheDocument();
  });

  it("renders empty state when connected but no data", () => {
    mockWs.mockReturnValue({
      data: null,
      isConnected: true,
      subscribe: vi.fn(),
      unsubscribe: vi.fn(),
    });

    renderWithProviders(<DecisionFeed />);
    expect(screen.getByTestId("decision-feed-empty")).toBeInTheDocument();
  });

  it("renders entries when WebSocket pushes data", () => {
    const entry = {
      id: "dec-001",
      timestamp: Date.now(),
      type: "trade" as const,
      message: "BUY RELIANCE at 2,450 x 4 qty",
      details: {
        strategy: "fibonacci_retracement",
        confidence: 0.78,
        ml_score: 0.65,
      },
    };

    // First render: no data yet
    mockWs.mockReturnValue({
      data: null,
      isConnected: true,
      subscribe: vi.fn(),
      unsubscribe: vi.fn(),
    });

    const { rerender } = renderWithProviders(<DecisionFeed />);

    // Second render: data arrives
    mockWs.mockReturnValue({
      data: entry,
      isConnected: true,
      subscribe: vi.fn(),
      unsubscribe: vi.fn(),
    });

    rerender(<DecisionFeed />);

    expect(screen.getByTestId("decision-feed")).toBeInTheDocument();
    expect(screen.getByText("BUY RELIANCE at 2,450 x 4 qty")).toBeInTheDocument();
  });

  it("expands entry details on click", () => {
    const entry = {
      id: "dec-002",
      timestamp: Date.now(),
      type: "trade" as const,
      message: "SELL TCS at 3,800",
      details: {
        strategy: "ema_crossover",
        confidence: 0.85,
        ml_score: 0.72,
        indicators: { rsi: 72.5, macd: 0.15 },
        risk_checks: ["DailyLossGuard: OK", "OTR: 12/50"],
        sizing: "2 qty (half-Kelly)",
      },
    };

    mockWs.mockReturnValue({
      data: entry,
      isConnected: true,
      subscribe: vi.fn(),
      unsubscribe: vi.fn(),
    });

    renderWithProviders(<DecisionFeed />);

    // Click to expand
    const entryEl = screen.getByTestId("decision-entry-dec-002");
    fireEvent.click(entryEl);

    // Verify detail sections appear
    expect(screen.getByText("ema_crossover")).toBeInTheDocument();
    expect(screen.getByText("85.0%")).toBeInTheDocument();
    expect(screen.getByText("0.720")).toBeInTheDocument();
  });

  it("handles array of entries from WebSocket", () => {
    const entries = [
      {
        id: "dec-010",
        timestamp: Date.now() - 5000,
        type: "info" as const,
        message: "Engine started",
      },
      {
        id: "dec-011",
        timestamp: Date.now(),
        type: "regime" as const,
        message: "Regime changed to TRENDING_UP",
      },
    ];

    mockWs.mockReturnValue({
      data: entries,
      isConnected: true,
      subscribe: vi.fn(),
      unsubscribe: vi.fn(),
    });

    renderWithProviders(<DecisionFeed />);
    expect(screen.getByText("Engine started")).toBeInTheDocument();
    expect(screen.getByText("Regime changed to TRENDING_UP")).toBeInTheDocument();
  });

  it("subscribes to decisions channel", () => {
    mockWs.mockReturnValue({
      data: null,
      isConnected: true,
      subscribe: vi.fn(),
      unsubscribe: vi.fn(),
    });

    renderWithProviders(<DecisionFeed />);
    expect(mockWs).toHaveBeenCalledWith("decisions");
  });
});
