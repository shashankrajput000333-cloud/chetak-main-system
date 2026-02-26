import { describe, it, expect } from "vitest";
import { render, screen } from "@/test/utils/render";
import { TaxBreakdown } from "./tax-breakdown";

describe("TaxBreakdown", () => {
  it("should render charge labels", () => {
    render(<TaxBreakdown turnover={1_000_000} grossPnl={15_000} />);
    expect(screen.getByText("STT")).toBeInTheDocument();
    expect(screen.getByText("GST (18%)")).toBeInTheDocument();
    expect(screen.getByText("SEBI Charges")).toBeInTheDocument();
    expect(screen.getByText("Stamp Duty")).toBeInTheDocument();
    expect(screen.getByText("Exchange Txn")).toBeInTheDocument();
  });

  it("should show total charges and net P&L", () => {
    render(<TaxBreakdown turnover={1_000_000} grossPnl={15_000} />);
    expect(screen.getByText("Total Charges")).toBeInTheDocument();
    expect(screen.getByText("Net P&L")).toBeInTheDocument();
  });

  it("should render heading", () => {
    render(<TaxBreakdown turnover={1_000_000} grossPnl={15_000} />);
    expect(screen.getByText("Charges Breakdown")).toBeInTheDocument();
  });
});
