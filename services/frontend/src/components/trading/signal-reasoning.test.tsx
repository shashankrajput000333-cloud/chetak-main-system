import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import { SignalReasoning, type SignalData } from "./signal-reasoning";

const mockSignal: SignalData = {
  id: "sig-test",
  symbol: "RELIANCE",
  direction: "BUY",
  confidence: 0.82,
  timestamp: Date.now(),
  strategy: "EMA Crossover",
  acted: true,
  indicators: [
    { name: "EMA(9)", value: 2850.5, weight: 0.35 },
    { name: "RSI(14)", value: 58.3, weight: 0.15 },
  ],
  regime: "trending",
  anomalyScore: 2.1,
  mlPenalty: 0.95,
};

describe("SignalReasoning", () => {
  it("should render signal symbol", () => {
    render(<SignalReasoning signal={mockSignal} />);
    expect(screen.getByText("RELIANCE")).toBeInTheDocument();
  });

  it("should render direction badge", () => {
    render(<SignalReasoning signal={mockSignal} />);
    expect(screen.getByText("BUY")).toBeInTheDocument();
  });

  it("should render acted badge", () => {
    render(<SignalReasoning signal={mockSignal} />);
    expect(screen.getByText("Acted")).toBeInTheDocument();
  });

  it("should render skipped badge for non-acted signal", () => {
    const skipped = { ...mockSignal, id: "sig-skip", acted: false };
    render(<SignalReasoning signal={skipped} />);
    expect(screen.getByText("Skipped")).toBeInTheDocument();
  });

  it("should render confidence percentage", () => {
    render(<SignalReasoning signal={mockSignal} />);
    expect(screen.getByText("82%")).toBeInTheDocument();
  });
});
