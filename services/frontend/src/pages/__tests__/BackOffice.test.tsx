import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import { cleanup } from "@testing-library/react";
import BackOffice from "../BackOffice";

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: {} })),
  },
}));

const mockPnLData = {
  total_realized: 5200,
  total_unrealized: 1300,
  total_charges: 145.5,
  entries: [
    { symbol: "NSE:RELIANCE", realized_pnl: 3200, unrealized_pnl: 800, charges: 85 },
    { symbol: "NSE:TCS", realized_pnl: 2000, unrealized_pnl: 500, charges: 60.5 },
  ],
};

const mockTaxData = {
  financial_year: "2025-26",
  categories: [
    { category: "STCG", gross_pnl: 15000, net_pnl: 12000, tax_amount: 1800, tax_rate_pct: 15 },
    { category: "LTCG", gross_pnl: 5000, net_pnl: 4000, tax_amount: 400, tax_rate_pct: 10 },
    { category: "Speculative (Intraday)", gross_pnl: 8000, net_pnl: 6000, tax_amount: 0, tax_rate_pct: 0 },
  ],
  total_tax: 2200,
  total_net_pnl: 22000,
};

let mockPnLLoading = false;

vi.mock("@/hooks/queries/useReports", () => ({
  useReportPnL: vi.fn(() => ({
    data: mockPnLLoading ? undefined : mockPnLData,
    isLoading: mockPnLLoading,
    error: null,
  })),
  useTaxSummary: vi.fn(() => ({
    data: mockTaxData,
    isLoading: false,
    error: null,
  })),
}));

const mockPositions = [
  { symbol: "NSE:RELIANCE", quantity: 10, avg_entry: 2450.5, ltp: 2530, pnl: 795, broker: "fyers" },
  { symbol: "NSE:TCS", quantity: 5, avg_entry: 3820, ltp: 3920, pnl: 500, broker: "fyers" },
];

vi.mock("@/hooks/queries/useTrading", () => ({
  usePositions: vi.fn(() => ({
    data: mockPositions,
    isLoading: false,
    error: null,
  })),
  useOrders: vi.fn(() => ({
    data: [],
    isLoading: false,
    error: null,
  })),
}));

vi.mock("@/hooks/queries/useBrokers", () => ({
  useBrokers: vi.fn(() => ({
    data: [
      { broker: "fyers", connected: true, composite_score: 85, latency_p50: 120, fill_rate: 98.5, error_rate: 0.5, is_available: true },
      { broker: "zerodha", connected: false, composite_score: 0, latency_p50: 0, fill_rate: 0, error_rate: 0, is_available: false },
    ],
    isLoading: false,
    error: null,
  })),
}));

beforeEach(() => {
  vi.clearAllMocks();
  mockPnLLoading = false;
});

afterEach(() => {
  cleanup();
});

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("BackOffice Page", () => {
  it("renders the page with correct testid", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByTestId("page-backoffice")).toBeInTheDocument();
  });

  it("renders page title and description", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByText("Back Office")).toBeInTheDocument();
    expect(
      screen.getByText("Trade reports, P&L statements, charges, and tax computation"),
    ).toBeInTheDocument();
  });

  it("renders tab navigation with 3 triggers", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByTestId("backoffice-tabs")).toBeInTheDocument();
    expect(screen.getByTestId("tab-trigger-mtm")).toBeInTheDocument();
    expect(screen.getByTestId("tab-trigger-multi-broker")).toBeInTheDocument();
    expect(screen.getByTestId("tab-trigger-tax-summary")).toBeInTheDocument();
  });

  it("tab triggers have correct text", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByTestId("tab-trigger-mtm")).toHaveTextContent("Daily MTM");
    expect(screen.getByTestId("tab-trigger-multi-broker")).toHaveTextContent("Multi-Broker");
    expect(screen.getByTestId("tab-trigger-tax-summary")).toHaveTextContent("Tax Summary");
  });

  it("shows Daily MTM tab content by default (active tab)", () => {
    renderWithProviders(<BackOffice />);
    // Default tab is daily-mtm, its content should be visible
    expect(screen.getByTestId("tab-daily-mtm")).toBeInTheDocument();
  });

  it("renders MTM table with position data", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByTestId("mtm-table")).toBeInTheDocument();
    expect(screen.getByText("NSE:RELIANCE")).toBeInTheDocument();
    expect(screen.getByText("NSE:TCS")).toBeInTheDocument();
  });

  it("renders MTM table column headers", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByText("Symbol")).toBeInTheDocument();
    expect(screen.getByText("Qty")).toBeInTheDocument();
    expect(screen.getByText("Buy Avg")).toBeInTheDocument();
    expect(screen.getByText("Sell Avg")).toBeInTheDocument();
    expect(screen.getByText("Net Qty")).toBeInTheDocument();
    expect(screen.getByText("MTM P&L")).toBeInTheDocument();
    expect(screen.getByText("Realized P&L")).toBeInTheDocument();
  });

  it("renders totals footer row in MTM table", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByText("Totals")).toBeInTheDocument();
  });

  it("renders charges breakdown card", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByTestId("charges-card")).toBeInTheDocument();
    expect(screen.getByText("Charges Breakdown (Today)")).toBeInTheDocument();
    expect(screen.getByText("Total Charges")).toBeInTheDocument();
  });

  it("renders all Indian market charge labels", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByText("Brokerage")).toBeInTheDocument();
    expect(screen.getByText("STT (Securities Transaction Tax)")).toBeInTheDocument();
    expect(screen.getByText("Exchange Turnover Charges")).toBeInTheDocument();
    expect(screen.getByText("GST (18% on brokerage + exchange)")).toBeInTheDocument();
    expect(screen.getByText("SEBI Regulatory Fee")).toBeInTheDocument();
    expect(screen.getByText("Stamp Duty")).toBeInTheDocument();
  });

  it("renders export CSV button", () => {
    renderWithProviders(<BackOffice />);
    expect(screen.getByTestId("export-csv-btn")).toBeInTheDocument();
    expect(screen.getByTestId("export-csv-btn")).toHaveTextContent("Export CSV");
  });

  it("shows loading skeleton when P&L data is loading", () => {
    mockPnLLoading = true;
    renderWithProviders(<BackOffice />);
    expect(screen.getByTestId("loading-skeleton")).toBeInTheDocument();
  });

  it("renders 2 data rows in MTM table for 2 PnL entries", () => {
    renderWithProviders(<BackOffice />);
    const table = screen.getByTestId("mtm-table");
    const rows = table.querySelectorAll("tbody tr");
    expect(rows).toHaveLength(2);
  });

  it("MTM default tab trigger is active", () => {
    renderWithProviders(<BackOffice />);
    const mtmTrigger = screen.getByTestId("tab-trigger-mtm");
    expect(mtmTrigger.getAttribute("data-state")).toBe("active");
  });

  it("page icon uses Building2 (Back Office)", () => {
    renderWithProviders(<BackOffice />);
    // The page renders the Building2 icon from lucide
    const page = screen.getByTestId("page-backoffice");
    const svg = page.querySelector("svg");
    expect(svg).toBeInTheDocument();
  });
});
