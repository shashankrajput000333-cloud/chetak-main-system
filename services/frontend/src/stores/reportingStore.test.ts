/**
 * Tests for reportingStore (Zustand).
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useReportingStore } from "./reportingStore";

describe("reportingStore", () => {
  beforeEach(() => {
    useReportingStore.setState({
      pnl: null,
      taxSummary: null,
      margin: null,
      exportLoading: false,
    });
  });

  it("has correct initial state", () => {
    const state = useReportingStore.getState();
    expect(state.pnl).toBeNull();
    expect(state.taxSummary).toBeNull();
    expect(state.margin).toBeNull();
    expect(state.exportLoading).toBe(false);
  });

  it("sets PnL data", () => {
    const pnl = {
      total_pnl: 50000,
      realized_pnl: 40000,
      unrealized_pnl: 10000,
      trades_count: 120,
    };
    useReportingStore.getState().setPnl(pnl);
    expect(useReportingStore.getState().pnl).toEqual(pnl);
  });

  it("sets tax summary", () => {
    const tax = {
      financial_year: "2024-25",
      short_term_gains: 50000,
      long_term_gains: 120000,
      total_tax: 34000,
    };
    useReportingStore.getState().setTaxSummary(tax);
    expect(useReportingStore.getState().taxSummary).toEqual(tax);
  });

  it("sets margin data", () => {
    const margin = {
      available: 100000,
      used: 30000,
      total: 130000,
      utilization_pct: 23.08,
    };
    useReportingStore.getState().setMargin(margin);
    expect(useReportingStore.getState().margin).toEqual(margin);
  });

  it("sets export loading state", () => {
    useReportingStore.getState().setExportLoading(true);
    expect(useReportingStore.getState().exportLoading).toBe(true);
    useReportingStore.getState().setExportLoading(false);
    expect(useReportingStore.getState().exportLoading).toBe(false);
  });

  it("resets all data", () => {
    const pnl = { total_pnl: 50000, realized_pnl: 40000, unrealized_pnl: 10000, trades_count: 120 };
    const tax = { financial_year: "2024-25", short_term_gains: 50000, long_term_gains: 120000, total_tax: 34000 };
    const margin = { available: 100000, used: 30000, total: 130000, utilization_pct: 23.08 };

    useReportingStore.getState().setPnl(pnl);
    useReportingStore.getState().setTaxSummary(tax);
    useReportingStore.getState().setMargin(margin);
    useReportingStore.getState().setExportLoading(true);

    useReportingStore.getState().reset();

    const state = useReportingStore.getState();
    expect(state.pnl).toBeNull();
    expect(state.taxSummary).toBeNull();
    expect(state.margin).toBeNull();
    expect(state.exportLoading).toBe(false);
  });
});
