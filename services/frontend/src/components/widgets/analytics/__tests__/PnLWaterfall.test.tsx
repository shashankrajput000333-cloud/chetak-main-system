import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import { PnLWaterfall } from "../PnLWaterfall";

vi.mock("react-plotly.js", () => ({
  default: (props: { data: unknown[] }) => (
    <div data-testid="mock-plotly" data-traces={props.data.length}>
      Plotly Waterfall
    </div>
  ),
}));

const sampleSummary = {
  gross_pnl: 50000,
  brokerage: 1200,
  stt: 800,
  exchange_fees: 400,
  gst: 250,
  sebi_fee: 50,
  stamp_duty: 150,
  slippage: 600,
  net_pnl: 46550,
};

describe("PnLWaterfall", () => {
  it("renders loading state", () => {
    render(<PnLWaterfall data={null} isLoading />);
    expect(screen.getByTestId("pnl-waterfall-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<PnLWaterfall data={null} error={new Error("fail")} />);
    expect(screen.getByTestId("pnl-waterfall-error")).toBeInTheDocument();
  });

  it("renders empty state when data is null", () => {
    render(<PnLWaterfall data={null} />);
    expect(screen.getByTestId("pnl-waterfall-empty")).toBeInTheDocument();
  });

  it("renders plotly waterfall with data", async () => {
    render(<PnLWaterfall data={sampleSummary} />);
    expect(screen.getByTestId("pnl-waterfall")).toBeInTheDocument();
    expect(screen.getByTestId("pnl-waterfall-plotly")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByTestId("mock-plotly")).toBeInTheDocument();
    });
  });
});
