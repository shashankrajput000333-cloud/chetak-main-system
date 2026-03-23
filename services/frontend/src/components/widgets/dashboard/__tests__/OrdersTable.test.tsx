import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { OrdersTable } from "../OrdersTable";

vi.mock("@/hooks/queries/useTrading", () => ({
  useOrders: vi.fn(),
  usePositions: vi.fn(() => ({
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

import { useOrders } from "@/hooks/queries/useTrading";
const mockHook = vi.mocked(useOrders);

const mockOrders = [
  {
    order_id: "ord-001",
    timestamp: Date.now() - 60000,
    symbol: "NSE:RELIANCE",
    side: "BUY",
    order_type: "MARKET",
    quantity: 10,
    price: 2450,
    status: "FILLED",
  },
  {
    order_id: "ord-002",
    timestamp: Date.now() - 120000,
    symbol: "NSE:TCS",
    side: "SELL",
    order_type: "LIMIT",
    quantity: 5,
    price: 3800,
    status: "PENDING",
  },
  {
    order_id: "ord-003",
    timestamp: Date.now() - 180000,
    symbol: "NSE:INFY",
    side: "BUY",
    order_type: "MARKET",
    quantity: 8,
    price: 1700,
    status: "REJECTED",
  },
];

beforeEach(() => {
  vi.clearAllMocks();
});

describe("OrdersTable", () => {
  it("renders loading state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: true,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByTestId("orders-table-loading")).toBeInTheDocument();
  });

  it("renders with order data", () => {
    mockHook.mockReturnValue({
      data: mockOrders,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByTestId("orders-table")).toBeInTheDocument();
    expect(screen.getByText("RELIANCE")).toBeInTheDocument();
    expect(screen.getByText("TCS")).toBeInTheDocument();
    expect(screen.getByText("INFY")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    mockHook.mockReturnValue({
      data: [],
      isLoading: false,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByTestId("orders-table-empty")).toBeInTheDocument();
    expect(screen.getByText("No orders today")).toBeInTheDocument();
  });

  it("renders error state", () => {
    mockHook.mockReturnValue({
      data: undefined,
      isLoading: false,
      error: new Error("API error"),
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByTestId("orders-table-error")).toBeInTheDocument();
  });

  it("shows FILLED badge with correct styling", () => {
    mockHook.mockReturnValue({
      data: [mockOrders[0]],
      isLoading: false,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByText("FILLED")).toBeInTheDocument();
  });

  it("shows PENDING badge", () => {
    mockHook.mockReturnValue({
      data: [mockOrders[1]],
      isLoading: false,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByText("PENDING")).toBeInTheDocument();
  });

  it("shows REJECTED badge", () => {
    mockHook.mockReturnValue({
      data: [mockOrders[2]],
      isLoading: false,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByText("REJECTED")).toBeInTheDocument();
  });

  it("renders column headers", () => {
    mockHook.mockReturnValue({
      data: mockOrders,
      isLoading: false,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByText("Time")).toBeInTheDocument();
    expect(screen.getByText("Symbol")).toBeInTheDocument();
    expect(screen.getByText("Side")).toBeInTheDocument();
    expect(screen.getByText("Type")).toBeInTheDocument();
    expect(screen.getByText("Qty")).toBeInTheDocument();
    expect(screen.getByText("Status")).toBeInTheDocument();
  });

  it("abbreviates order types (MARKET -> MKT)", () => {
    mockHook.mockReturnValue({
      data: [mockOrders[0]],
      isLoading: false,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByText("MKT")).toBeInTheDocument();
  });

  it("handles nested orders response format", () => {
    mockHook.mockReturnValue({
      data: { orders: mockOrders },
      isLoading: false,
      error: null,
    } as ReturnType<typeof useOrders>);

    renderWithProviders(<OrdersTable />);
    expect(screen.getByTestId("orders-table")).toBeInTheDocument();
    expect(screen.getByText("RELIANCE")).toBeInTheDocument();
  });
});
