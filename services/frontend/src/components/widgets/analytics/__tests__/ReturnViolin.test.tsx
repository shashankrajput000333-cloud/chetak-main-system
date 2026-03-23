import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { ReturnViolin } from "../ReturnViolin";

// Mock react-plotly.js — Plotly requires browser globals not available in jsdom
vi.mock("react-plotly.js", () => ({
  default: (props: { data: unknown[] }) => (
    <div data-testid="mock-plotly" data-traces={props.data.length}>
      Plotly Violin
    </div>
  ),
}));

const sampleData = [
  { date: "2026-01-01", return_pct: 1.2 },
  { date: "2026-01-02", return_pct: -0.5 },
  { date: "2026-01-03", return_pct: 0.8 },
  { date: "2026-01-04", return_pct: -1.3 },
  { date: "2026-01-05", return_pct: 2.1 },
];

describe("ReturnViolin", () => {
  it("renders loading state", () => {
    render(<ReturnViolin data={[]} isLoading />);
    expect(screen.getByTestId("return-violin-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<ReturnViolin data={[]} error={new Error("fail")} />);
    expect(screen.getByTestId("return-violin-error")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    render(<ReturnViolin data={[]} />);
    expect(screen.getByTestId("return-violin-empty")).toBeInTheDocument();
  });

  it("renders plotly container with data", async () => {
    render(<ReturnViolin data={sampleData} strategyName="EMA Crossover" />);
    expect(screen.getByTestId("return-violin")).toBeInTheDocument();
    expect(screen.getByTestId("return-violin-plotly")).toBeInTheDocument();
    // The lazy-loaded mock should resolve
    await waitFor(() => {
      expect(screen.getByTestId("mock-plotly")).toBeInTheDocument();
    });
  });
});
