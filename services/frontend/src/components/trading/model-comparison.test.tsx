import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import { ModelComparison, type ModelMetrics } from "./model-comparison";

const champion: ModelMetrics = {
  name: "EMA-v3",
  accuracy: 0.72,
  avgConfidence: 0.81,
  pnlContribution: 45_000,
  signalCount: 120,
  avgLatencyMs: 12,
};

const challenger: ModelMetrics = {
  name: "LSTM-v1",
  accuracy: 0.68,
  avgConfidence: 0.75,
  pnlContribution: 32_000,
  signalCount: 95,
  avgLatencyMs: 18,
};

describe("ModelComparison", () => {
  it("should render champion and challenger badges", () => {
    render(<ModelComparison champion={champion} challenger={challenger} />);
    expect(screen.getByText("Champion")).toBeInTheDocument();
    expect(screen.getByText("Challenger")).toBeInTheDocument();
  });

  it("should display model names", () => {
    render(<ModelComparison champion={champion} challenger={challenger} />);
    expect(screen.getByText("EMA-v3")).toBeInTheDocument();
    expect(screen.getByText("LSTM-v1")).toBeInTheDocument();
  });

  it("should show accuracy percentages", () => {
    render(<ModelComparison champion={champion} challenger={challenger} />);
    expect(screen.getByText("72.0%")).toBeInTheDocument();
    expect(screen.getByText("68.0%")).toBeInTheDocument();
  });
});
