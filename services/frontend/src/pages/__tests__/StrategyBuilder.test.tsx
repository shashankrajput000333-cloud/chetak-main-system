import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, userEvent } from "@/test/test-utils";
import StrategyBuilder from "../StrategyBuilder";
import { useBuilderStore } from "@/components/widgets/builder/useBuilderStore";

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
  },
}));

// Mock the VisualBuilder module to avoid lazy loading and @xyflow/react dependency
vi.mock("@/components/widgets/builder/VisualBuilder", () => ({
  VisualBuilder: () => (
    <div data-testid="visual-builder">
      <div data-testid="block-palette">Block Palette</div>
      <div data-testid="mock-react-flow">Canvas</div>
      <div data-testid="compile-btn">Compile to Strategy</div>
    </div>
  ),
}));

describe("StrategyBuilder Page", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useBuilderStore.getState().reset();
  });

  it("renders the page with title", () => {
    renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("page-builder")).toBeInTheDocument();
    expect(screen.getByText("Strategy Builder")).toBeInTheDocument();
  });

  it("renders two tabs: Natural Language and Visual Builder", () => {
    renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("tab-nl")).toBeInTheDocument();
    expect(screen.getByTestId("tab-visual")).toBeInTheDocument();
  });

  it("starts on Natural Language tab by default", () => {
    renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("nl-strategy-input")).toBeInTheDocument();
    expect(screen.getByTestId("tab-nl")).toHaveAttribute("data-state", "active");
  });

  it("switches to Visual Builder tab via store and re-render", () => {
    const { rerender } = renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("tab-nl")).toHaveAttribute("data-state", "active");

    // Switch mode via store (simulates what onValueChange does)
    useBuilderStore.getState().setMode("visual");
    rerender(<StrategyBuilder />);

    expect(useBuilderStore.getState().mode).toBe("visual");
  });

  it("renders the preview panel", () => {
    renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("preview-panel")).toBeInTheDocument();
  });

  it("renders empty strategy preview initially", () => {
    renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("strategy-preview-empty")).toBeInTheDocument();
  });

  it("shows strategy preview after parsing NL input", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "RSI Strategy",
      params: { period: 14 },
      indicators: ["RSI"],
      regimeAffinity: { TRENDING_UP: 0.5 },
    });

    renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("strategy-preview")).toBeInTheDocument();
    expect(screen.getByTestId("strategy-type-badge")).toHaveTextContent("mean_reversion");
  });

  it("tab click triggers mode change via userEvent", async () => {
    const user = userEvent.setup();
    renderWithProviders(<StrategyBuilder />);

    expect(useBuilderStore.getState().mode).toBe("nl");

    await user.click(screen.getByTestId("tab-visual"));
    expect(useBuilderStore.getState().mode).toBe("visual");

    await user.click(screen.getByTestId("tab-nl"));
    expect(useBuilderStore.getState().mode).toBe("nl");
  });

  it("NL tab contains textarea and submit button", () => {
    renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("nl-textarea")).toBeInTheDocument();
    expect(screen.getByTestId("nl-submit-btn")).toBeInTheDocument();
  });

  it("Visual tab renders lazy-loaded builder after switching", async () => {
    const user = userEvent.setup();
    renderWithProviders(<StrategyBuilder />);

    await user.click(screen.getByTestId("tab-visual"));

    // Wait for lazy component to resolve
    expect(await screen.findByTestId("visual-builder")).toBeInTheDocument();
  });

  it("shows backtest progress when backtest is initiated", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "Test",
      params: {},
      indicators: [],
      regimeAffinity: {},
    });
    useBuilderStore.getState().setBacktestResult({
      taskId: "bt_123",
      status: "running",
      progress: 0,
      totalSymbols: 200,
      completedSymbols: 0,
      results: [],
    });

    renderWithProviders(<StrategyBuilder />);
    expect(screen.getByTestId("backtest-progress")).toBeInTheDocument();
  });

  it("description subtitle is present", () => {
    renderWithProviders(<StrategyBuilder />);
    expect(
      screen.getByText(/Natural language strategy design · Visual pipeline editor/i),
    ).toBeInTheDocument();
  });
});
