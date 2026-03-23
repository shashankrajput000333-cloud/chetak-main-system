import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { PositionsTable } from "../PositionsTable";

vi.mock("@/hooks/queries/useTrading", () => ({
  usePositions: vi.fn(),
  useOrders: vi.fn(() => ({
    data: undefined,
    isLoading: false,
    error: null,
  })),
  useLivePnL: vi.fn(() => ({
    data: undefined,
    isLoading: false,
    error: null,
  })),
}));

import { usePositions } from "@/hooks/queries/useTrading";
const mockHook = vi.mocked(usePositions);

const mockPositions = [
  {
    symbol: "NSE:RELIANCE",
    side: "BUY",
    quantity: 10,
    avg_entry_price: 2450.5,
    current_price: 2480.0,
    unrealized_pnl: 295,
    unrealized_pnl_pct: 1.2,
    strategy_id: "ema_crossover",
  },
  {
    symbol: "NSE:TCS",
    side: "SELL",
    quantity: 5,
    avg_entry_price: 3800.0,
    current_price: 3750.0,
    unrealized_pnl: 250,
    unrealized_pnl_pct: 1.31,
    strategy_id: "fibonacci_retracement",
  },
];

beforeEach(() => {
  vi.clearAllMocks();
});

describe("PositionsTable", () => {
  it("renders loading state with skeletons", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof usePositions>);

    renderWithProviders(<PositionsTable />);
    expect(screen.getByTestId("positions-table-loading")).toBeInTheDocument();
  });

  it("renders with position data", () => {
    mockHook.mockReturnValue({
      data: mockPositions,
      isLoading: false,
      error: null,
    } as ReturnType<typeof usePositions>);

    renderWithProviders(<PositionsTable />);
    expect(screen.getByTestId("positions-table")).toBeInTheDocument();
    expect(screen.getByText("RELIANCE")).toBeInTheDocument();
    expect(screen.getByText("TCS")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    mockHook.mockReturnValue({
      data: [],
      isLoading: false,
      error: null,
    } as ReturnType<typeof usePositions>);

    renderWithProviders(<PositionsTable />);
    expect(screen.getByTestId("positions-table-empty")).toBeInTheDocument();
    expect(screen.getByText("No open positions")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
    } as ReturnType<typeof usePositions>);

    renderWithProviders(<PositionsTable />);
    expect(screen.getByTestId("positions-table-error")).toBeInTheDocument();
    expect(screen.getByText("Failed to load positions")).toBeInTheDocument();
  });

  it("shows LONG badge for BUY side", () => {
    mockHook.mockReturnValue({
      data: [mockPositions[0]],
      isLoading: false,
      error: null,
    } as ReturnType<typeof usePositions>);

    renderWithProviders(<PositionsTable />);
    expect(screen.getByText("LONG")).toBeInTheDocument();
  });

  it("shows SHORT badge for SELL side", () => {
    mockHook.mockReturnValue({
      data: [mockPositions[1]],
      isLoading: false,
      error: null,
    } as ReturnType<typeof usePositions>);

    renderWithProviders(<PositionsTable />);
    expect(screen.getByText("SHORT")).toBeInTheDocument();
  });

  it("renders column headers", () => {
    mockHook.mockReturnValue({
      data: mockPositions,
      isLoading: false,
      error: null,
    } as ReturnType<typeof usePositions>);

    renderWithProviders(<PositionsTable />);
    expect(screen.getByText("Symbol")).toBeInTheDocument();
    expect(screen.getByText("Side")).toBeInTheDocument();
    expect(screen.getByText("Qty")).toBeInTheDocument();
    expect(screen.getByText("Entry")).toBeInTheDocument();
    expect(screen.getByText("Current")).toBeInTheDocument();
  });

  it("handles nested positions response format", () => {
    mockHook.mockReturnValue({
      data: { positions: mockPositions },
      isLoading: false,
      error: null,
    } as ReturnType<typeof usePositions>);

    renderWithProviders(<PositionsTable />);
    expect(screen.getByTestId("positions-table")).toBeInTheDocument();
    expect(screen.getByText("RELIANCE")).toBeInTheDocument();
  });
});
