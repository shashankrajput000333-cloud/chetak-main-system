import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { CapitalSankey } from "../CapitalSankey";

vi.mock("react-plotly.js", () => ({
  default: (props: { data: unknown[] }) => (
    <div data-testid="mock-plotly" data-traces={props.data.length}>
      Plotly Sankey
    </div>
  ),
}));

const sampleData = {
  initial_capital: 100000,
  strategy_allocations: [
    { name: "EMA Crossover", amount: 40000 },
    { name: "Mean Reversion", amount: 35000 },
    { name: "Momentum", amount: 25000 },
  ],
  realized_pnl: 12000,
  unrealized_pnl: 3500,
  total_fees: 2800,
  net_value: 112700,
};

describe("CapitalSankey", () => {
  it("renders loading state", () => {
    render(<CapitalSankey data={null} isLoading />);
    expect(screen.getByTestId("capital-sankey-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<CapitalSankey data={null} error={new Error("fail")} />);
    expect(screen.getByTestId("capital-sankey-error")).toBeInTheDocument();
  });

  it("renders empty state when data is null", () => {
    render(<CapitalSankey data={null} />);
    expect(screen.getByTestId("capital-sankey-empty")).toBeInTheDocument();
  });

  it("renders plotly sankey with data", async () => {
    render(<CapitalSankey data={sampleData} />);
    expect(screen.getByTestId("capital-sankey")).toBeInTheDocument();
    expect(screen.getByTestId("capital-sankey-plotly")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId("mock-plotly")).toBeInTheDocument();
    });
  });
});
