import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderWithProviders, screen, fireEvent } from "@/test/test-utils";
import { StrategyPreview } from "../StrategyPreview";
import { useBuilderStore } from "../useBuilderStore";

// Mock API client
vi.mock("@/api/client", () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
  },
}));

describe("StrategyPreview", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useBuilderStore.getState().reset();
  });

  it("renders empty state when no strategy is parsed", () => {
    renderWithProviders(<StrategyPreview />);
    expect(screen.getByTestId("strategy-preview-empty")).toBeInTheDocument();
    expect(screen.getByText(/describe a strategy/i)).toBeInTheDocument();
  });

  it("renders strategy preview when strategy is parsed", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "RSI Mean Reversion",
      params: { period: 14, threshold: 30 },
      indicators: ["RSI", "MACD"],
      regimeAffinity: {
        TRENDING_UP: 0.5,
        TRENDING_DOWN: 0.8,
        LOW_VOL: 0.7,
        HIGH_VOL: 0.3,
        CRISIS: 0.1,
      },
    });

    renderWithProviders(<StrategyPreview />);
    expect(screen.getByTestId("strategy-preview")).toBeInTheDocument();
    expect(screen.getByTestId("strategy-type-badge")).toHaveTextContent("mean_reversion");
  });

  it("shows strategy name input", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "ema_crossover",
      name: "EMA Crossover",
      params: {},
      indicators: ["EMA"],
      regimeAffinity: {},
    });

    renderWithProviders(<StrategyPreview />);
    const input = screen.getByTestId("strategy-name-input") as HTMLInputElement;
    expect(input).toBeInTheDocument();
    expect(input.value).toBe("EMA Crossover");
  });

  it("displays parameters", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "Test",
      params: { period: 14, threshold: 30, stop_loss_pct: 2 },
      indicators: [],
      regimeAffinity: {},
    });

    renderWithProviders(<StrategyPreview />);
    expect(screen.getByText("period")).toBeInTheDocument();
    expect(screen.getByText("14")).toBeInTheDocument();
    expect(screen.getByText("threshold")).toBeInTheDocument();
    expect(screen.getByText("30")).toBeInTheDocument();
  });

  it("displays regime affinity bars", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "Test",
      params: {},
      indicators: [],
      regimeAffinity: {
        TRENDING_UP: 0.6,
        TRENDING_DOWN: 0.4,
        LOW_VOL: 0.8,
        HIGH_VOL: 0.3,
        CRISIS: 0.1,
      },
    });

    renderWithProviders(<StrategyPreview />);
    expect(screen.getByTestId("regime-bar-TRENDING_UP")).toBeInTheDocument();
    expect(screen.getByTestId("regime-bar-LOW_VOL")).toBeInTheDocument();
    expect(screen.getByTestId("regime-bar-CRISIS")).toBeInTheDocument();
  });

  it("displays indicator badges", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "Test",
      params: {},
      indicators: ["RSI", "MACD", "VWAP"],
      regimeAffinity: {},
    });

    renderWithProviders(<StrategyPreview />);
    expect(screen.getByTestId("indicator-badge-RSI")).toBeInTheDocument();
    expect(screen.getByTestId("indicator-badge-MACD")).toBeInTheDocument();
    expect(screen.getByTestId("indicator-badge-VWAP")).toBeInTheDocument();
  });

  it("shows backtest CTA button", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "Test",
      params: {},
      indicators: [],
      regimeAffinity: {},
    });

    renderWithProviders(<StrategyPreview />);
    expect(screen.getByTestId("backtest-cta-btn")).toBeInTheDocument();
    expect(screen.getByTestId("backtest-cta-btn")).toHaveTextContent("Backtest Across Universe");
  });

  it("shows save as draft button", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "Test",
      params: {},
      indicators: [],
      regimeAffinity: {},
    });

    renderWithProviders(<StrategyPreview />);
    expect(screen.getByTestId("save-draft-btn")).toBeInTheDocument();
  });

  it("triggers backtest when CTA is clicked", () => {
    useBuilderStore.getState().setParsedStrategy({
      type: "mean_reversion",
      name: "Test",
      params: {},
      indicators: [],
      regimeAffinity: {},
    });

    renderWithProviders(<StrategyPreview />);
    fireEvent.click(screen.getByTestId("backtest-cta-btn"));

    const state = useBuilderStore.getState();
    expect(state.isBacktesting).toBe(true);
    expect(state.backtestResult).not.toBeNull();
    expect(state.backtestResult!.status).toBe("running");
  });
});
