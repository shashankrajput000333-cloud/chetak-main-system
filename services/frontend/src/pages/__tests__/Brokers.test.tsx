import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen } from "@/test/test-utils";
import Brokers from "../Brokers";

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: {} })),
  },
}));

// Mock useBrokers
const mockBrokersData = [
  {
    broker: "fyers",
    connected: true,
    composite_score: 85.5,
    latency_p50: 120,
    fill_rate: 98.5,
    error_rate: 0.5,
    is_available: true,
  },
  {
    broker: "zerodha",
    connected: false,
    composite_score: 0,
    latency_p50: 0,
    fill_rate: 0,
    error_rate: 0,
    is_available: false,
  },
  {
    broker: "upstox",
    connected: false,
    composite_score: 72,
    latency_p50: 180,
    fill_rate: 95,
    error_rate: 1.2,
    is_available: true,
  },
  {
    broker: "shoonya",
    connected: false,
    composite_score: 0,
    latency_p50: 0,
    fill_rate: 0,
    error_rate: 0,
    is_available: false,
  },
];

let mockBrokersLoading = false;

vi.mock("@/hooks/queries/useBrokers", () => ({
  useBrokers: vi.fn(() => ({
    data: mockBrokersLoading ? undefined : mockBrokersData,
    isLoading: mockBrokersLoading,
    error: null,
  })),
  useBrokerTokenStatus: vi.fn((brokerName: string) => {
    const tokenMap: Record<string, unknown> = {
      fyers: {
        broker: "fyers",
        has_token: true,
        token_status: "valid",
        obtained_at_ms: Date.now() - 3_600_000,
        expires_at_ms: Date.now() + 10_800_000,
      },
      zerodha: {
        broker: "zerodha",
        has_token: false,
        token_status: "not_obtained",
        obtained_at_ms: 0,
        expires_at_ms: 0,
      },
      upstox: {
        broker: "upstox",
        has_token: true,
        token_status: "valid",
        obtained_at_ms: Date.now() - 7_200_000,
        expires_at_ms: Date.now() + 7_200_000,
      },
      shoonya: {
        broker: "shoonya",
        has_token: false,
        token_status: "not_obtained",
        obtained_at_ms: 0,
        expires_at_ms: 0,
      },
    };
    return {
      data: mockBrokersLoading ? undefined : tokenMap[brokerName],
      isLoading: mockBrokersLoading,
      error: null,
    };
  }),
}));

// No useRisk mock needed -- Brokers page only uses useBrokers + useBrokerTokenStatus

beforeEach(() => {
  vi.clearAllMocks();
  mockBrokersLoading = false;
});

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("Brokers Page", () => {
  it("renders the page with correct testid", () => {
    renderWithProviders(<Brokers />);
    expect(screen.getByTestId("page-brokers")).toBeInTheDocument();
  });

  it("renders page title and description", () => {
    renderWithProviders(<Brokers />);
    expect(screen.getByText("Broker Connectivity")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Multi-broker execution layer · Auto-login · Smart order routing",
      ),
    ).toBeInTheDocument();
  });

  it("renders broker grid with 4 cards", () => {
    renderWithProviders(<Brokers />);
    expect(screen.getByTestId("broker-grid")).toBeInTheDocument();
    expect(screen.getByTestId("broker-card-fyers")).toBeInTheDocument();
    expect(screen.getByTestId("broker-card-zerodha")).toBeInTheDocument();
    expect(screen.getByTestId("broker-card-upstox")).toBeInTheDocument();
    expect(screen.getByTestId("broker-card-shoonya")).toBeInTheDocument();
  });

  it("shows connected status for fyers", () => {
    renderWithProviders(<Brokers />);
    const status = screen.getByTestId("broker-status-fyers");
    expect(status).toHaveTextContent("Connected");
  });

  it("shows disconnected status for zerodha", () => {
    renderWithProviders(<Brokers />);
    const status = screen.getByTestId("broker-status-zerodha");
    expect(status).toHaveTextContent("Disconnected");
  });

  it("shows reconnecting status for upstox (available but not connected)", () => {
    renderWithProviders(<Brokers />);
    const status = screen.getByTestId("broker-status-upstox");
    expect(status).toHaveTextContent("Reconnecting");
  });

  it("displays broker display names", () => {
    renderWithProviders(<Brokers />);
    expect(screen.getByText("Fyers")).toBeInTheDocument();
    expect(screen.getByText("Zerodha (Kite)")).toBeInTheDocument();
    expect(screen.getByText("Upstox")).toBeInTheDocument();
    expect(screen.getByText("Shoonya (Finvasia)")).toBeInTheDocument();
  });

  it("displays masked account IDs", () => {
    renderWithProviders(<Brokers />);
    expect(screen.getByText("FY****789")).toBeInTheDocument();
    expect(screen.getByText("ZR****789")).toBeInTheDocument();
    expect(screen.getByText("UP****789")).toBeInTheDocument();
    expect(screen.getByText("SN****789")).toBeInTheDocument();
  });

  it("shows auto-login status for each broker", () => {
    renderWithProviders(<Brokers />);
    // Fyers, Upstox, Shoonya have TOTP; Zerodha has Manual OAuth
    const totpBadges = screen.getAllByText("TOTP Configured");
    expect(totpBadges).toHaveLength(3);
    const manualBadges = screen.getAllByText("Manual OAuth");
    expect(manualBadges).toHaveLength(1);
  });

  it("shows token status for fyers (valid)", () => {
    renderWithProviders(<Brokers />);
    const fyers = screen.getByTestId("broker-card-fyers");
    expect(fyers).toHaveTextContent("valid");
  });

  it("shows token status for zerodha (not_obtained)", () => {
    renderWithProviders(<Brokers />);
    const zerodha = screen.getByTestId("broker-card-zerodha");
    expect(zerodha).toHaveTextContent("not_obtained");
  });

  it("shows last connected time for fyers", () => {
    renderWithProviders(<Brokers />);
    const fyers = screen.getByTestId("broker-card-fyers");
    // Should show "1h ago" or similar from formatTimeAgo
    expect(fyers).toHaveTextContent(/ago/);
  });

  it("shows token expiry countdown for fyers", () => {
    renderWithProviders(<Brokers />);
    const fyers = screen.getByTestId("broker-card-fyers");
    expect(fyers).toHaveTextContent(/remaining/);
  });

  it("displays scoring metrics for connected broker", () => {
    renderWithProviders(<Brokers />);
    const fyers = screen.getByTestId("broker-card-fyers");
    // Score, Fill Rate, Latency P50, Error Rate should be visible
    expect(fyers).toHaveTextContent("Score");
    expect(fyers).toHaveTextContent("Fill Rate");
    expect(fyers).toHaveTextContent("Latency P50");
    expect(fyers).toHaveTextContent("Error Rate");
  });

  it("shows loading skeletons when data is loading", () => {
    mockBrokersLoading = true;
    renderWithProviders(<Brokers />);
    // All 4 cards should be loading
    expect(screen.getByTestId("broker-card-fyers")).toBeInTheDocument();
    expect(screen.getByTestId("broker-card-zerodha")).toBeInTheDocument();
  });

  it("displays broker short name badges with correct text", () => {
    renderWithProviders(<Brokers />);
    expect(screen.getByText("FY")).toBeInTheDocument();
    expect(screen.getByText("ZR")).toBeInTheDocument();
    expect(screen.getByText("UP")).toBeInTheDocument();
    expect(screen.getByText("SN")).toBeInTheDocument();
  });
});
