import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent } from "@/test/test-utils";
import SettingsPage from "../Settings";

// ---------------------------------------------------------------------------
// Mocks
// ---------------------------------------------------------------------------

vi.mock("@/api/client", () => ({
  default: {
    get: vi.fn(() => Promise.resolve({ data: {} })),
    post: vi.fn(() => Promise.resolve({ data: {} })),
  },
}));

// Mock auth store
const mockAuthState = {
  token: "eyJhbGciOiJIUzI1NiJ9.abc123.xyz456",
  username: "admin",
  role: "admin",
  isAuthenticated: true,
  login: vi.fn(),
  logout: vi.fn(),
};

vi.mock("@/stores/auth.store", () => ({
  useAuthStore: (selector: (s: typeof mockAuthState) => unknown) =>
    selector(mockAuthState),
}));

// Mock UI store
let mockDensity = "normal";
const mockSetDensity = vi.fn((d: string) => {
  mockDensity = d;
});
const mockSetChatPanelOpen = vi.fn();

vi.mock("@/stores/ui.store", () => ({
  useUIStore: (selector: (s: Record<string, unknown>) => unknown) =>
    selector({
      density: mockDensity,
      setDensity: mockSetDensity,
      chatPanelOpen: false,
      setChatPanelOpen: mockSetChatPanelOpen,
    }),
}));

// Mock useSystem
vi.mock("@/hooks/queries/useSystem", () => ({
  useSystemHealth: vi.fn(() => ({
    data: {
      containers: [
        { name: "vault", codename: "vault", status: "healthy", port: 5432 },
        { name: "pulse", codename: "pulse", status: "healthy", port: 6379 },
        { name: "herald", codename: "herald", status: "healthy", port: 9092 },
        { name: "forge", codename: "forge", status: "healthy", port: 8000 },
        { name: "brain", codename: "brain", status: "healthy", port: 8002 },
      ],
      celery: { workers: 3, active_tasks: 2, queued_tasks: 0 },
      kafka: { connected: true, consumer_lag: 5 },
      database: { connected: true, pool_size: 20, pool_free: 15 },
      redis: { connected: true, used_memory_mb: 42.5 },
      overall: "healthy",
    },
    isLoading: false,
    error: null,
  })),
}));

// Mock useRisk
vi.mock("@/hooks/queries/useRisk", () => ({
  useRiskMetrics: vi.fn(() => ({
    data: {
      daily_loss_limit: 50000,
      max_position_size: 5,
      max_order_value: 100000,
      otr_limit: 50,
    },
    isLoading: false,
    error: null,
  })),
  useKillSwitchStatus: vi.fn(() => ({
    data: { active: false },
    isLoading: false,
    error: null,
  })),
}));

// Mock config
vi.mock("@/config", () => ({
  API_BASE_URL: "/api/v1",
  IS_PRODUCTION: false,
  AI_CHAT_ENABLED: true,
  AUTH_DISABLED: false,
}));

beforeEach(() => {
  vi.clearAllMocks();
  mockDensity = "normal";
});

// ---------------------------------------------------------------------------
// Tests
// ---------------------------------------------------------------------------

describe("Settings Page", () => {
  it("renders the page with correct testid", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByTestId("page-settings")).toBeInTheDocument();
  });

  it("renders page title and description", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByText("Settings")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Platform configuration and system health (read-only -- use AI Chat to modify)",
      ),
    ).toBeInTheDocument();
  });

  // -- Account section --
  it("renders account section", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByTestId("settings-account")).toBeInTheDocument();
  });

  it("shows username and role from auth store", () => {
    renderWithProviders(<SettingsPage />);
    const account = screen.getByTestId("settings-account");
    // Username "admin" appears as both username and role
    expect(account).toHaveTextContent("admin");
    // Role should appear in a badge
    const allAdmin = screen.getAllByText("admin");
    expect(allAdmin.length).toBeGreaterThanOrEqual(2);
  });

  it("shows masked JWT token", () => {
    renderWithProviders(<SettingsPage />);
    // Token "eyJhbGciOiJIUzI1NiJ9.abc123.xyz456" masked: first 6 + ... + last 4
    expect(screen.getByText("eyJhbG...z456")).toBeInTheDocument();
  });

  it("shows API base URL", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByText("/api/v1")).toBeInTheDocument();
  });

  // -- Risk limits section --
  it("renders risk limits section", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByTestId("settings-risk")).toBeInTheDocument();
  });

  it("shows daily loss limit", () => {
    renderWithProviders(<SettingsPage />);
    const risk = screen.getByTestId("settings-risk");
    expect(risk).toHaveTextContent("Daily Loss Limit");
  });

  it("shows max position size", () => {
    renderWithProviders(<SettingsPage />);
    const risk = screen.getByTestId("settings-risk");
    expect(risk).toHaveTextContent("Max Position Size");
    expect(risk).toHaveTextContent("5 qty");
  });

  it("shows OTR limit (SEBI)", () => {
    renderWithProviders(<SettingsPage />);
    const risk = screen.getByTestId("settings-risk");
    expect(risk).toHaveTextContent("OTR Limit (SEBI)");
    expect(risk).toHaveTextContent("50/sec");
  });

  it("shows kill switch inactive status", () => {
    renderWithProviders(<SettingsPage />);
    const risk = screen.getByTestId("settings-risk");
    expect(risk).toHaveTextContent("Kill Switch");
    expect(risk).toHaveTextContent("Inactive");
  });

  it("shows read-only badge on risk section", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByText("Read-Only")).toBeInTheDocument();
  });

  it("shows chat CTA button in risk section", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByTestId("open-chat-btn")).toBeInTheDocument();
    expect(screen.getByText("Use AI Chat to modify risk limits")).toBeInTheDocument();
  });

  it("clicking Open Chat opens chat panel", () => {
    renderWithProviders(<SettingsPage />);
    fireEvent.click(screen.getByTestId("open-chat-btn"));
    expect(mockSetChatPanelOpen).toHaveBeenCalledWith(true);
  });

  // -- Workspace section --
  it("renders workspace section", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByTestId("settings-workspace")).toBeInTheDocument();
  });

  it("shows density toggle with 3 options", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByTestId("density-toggle")).toBeInTheDocument();
    expect(screen.getByTestId("density-compact")).toBeInTheDocument();
    expect(screen.getByTestId("density-normal")).toBeInTheDocument();
    expect(screen.getByTestId("density-relaxed")).toBeInTheDocument();
  });

  it("clicking density option calls setDensity", () => {
    renderWithProviders(<SettingsPage />);
    fireEvent.click(screen.getByTestId("density-compact"));
    expect(mockSetDensity).toHaveBeenCalledWith("compact");
  });

  it("shows keyboard shortcuts", () => {
    renderWithProviders(<SettingsPage />);
    const workspace = screen.getByTestId("settings-workspace");
    expect(workspace).toHaveTextContent("Ctrl+1");
    expect(workspace).toHaveTextContent("Trading");
    expect(workspace).toHaveTextContent("Ctrl+2");
    expect(workspace).toHaveTextContent("Analytics");
    expect(workspace).toHaveTextContent("Ctrl+3");
    expect(workspace).toHaveTextContent("Risk");
  });

  // -- System info section --
  it("renders system info section", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByTestId("settings-system")).toBeInTheDocument();
  });

  it("shows overall system health badge", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByText("HEALTHY")).toBeInTheDocument();
  });

  it("shows database status", () => {
    renderWithProviders(<SettingsPage />);
    const system = screen.getByTestId("settings-system");
    expect(system).toHaveTextContent("Database (TimescaleDB)");
    expect(system).toHaveTextContent("Connected");
    expect(system).toHaveTextContent("Pool: 15/20");
  });

  it("shows Redis status with memory usage", () => {
    renderWithProviders(<SettingsPage />);
    const system = screen.getByTestId("settings-system");
    expect(system).toHaveTextContent("Redis");
    expect(system).toHaveTextContent("42.5 MB");
  });

  it("shows Kafka status", () => {
    renderWithProviders(<SettingsPage />);
    const system = screen.getByTestId("settings-system");
    expect(system).toHaveTextContent("Kafka");
    expect(system).toHaveTextContent("Lag: 5");
  });

  it("shows Celery worker stats", () => {
    renderWithProviders(<SettingsPage />);
    const system = screen.getByTestId("settings-system");
    expect(system).toHaveTextContent("Celery Workers");
    expect(system).toHaveTextContent("3"); // workers count
  });

  it("shows service badges", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByText("vault:5432")).toBeInTheDocument();
    expect(screen.getByText("pulse:6379")).toBeInTheDocument();
    expect(screen.getByText("herald:9092")).toBeInTheDocument();
    expect(screen.getByText("forge:8000")).toBeInTheDocument();
    expect(screen.getByText("brain:8002")).toBeInTheDocument();
  });

  it("renders 4 sections in a grid layout", () => {
    renderWithProviders(<SettingsPage />);
    expect(screen.getByTestId("settings-account")).toBeInTheDocument();
    expect(screen.getByTestId("settings-risk")).toBeInTheDocument();
    expect(screen.getByTestId("settings-workspace")).toBeInTheDocument();
    expect(screen.getByTestId("settings-system")).toBeInTheDocument();
  });
});
