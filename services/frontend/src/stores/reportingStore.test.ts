/**
 * Tests for reportingStore (Zustand).
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useReportingStore } from "./reportingStore";

describe("reportingStore", () => {
  beforeEach(() => {
    useReportingStore.setState({
      reports: [],
      currentReport: null,
      taxSummary: null,
      loading: false,
    });
  });

  it("has correct initial state", () => {
    const state = useReportingStore.getState();
    expect(state.reports).toEqual([]);
    expect(state.currentReport).toBeNull();
    expect(state.taxSummary).toBeNull();
    expect(state.loading).toBe(false);
  });

  it("sets reports list", () => {
    const reports = [
      { report_uid: "r-1", title: "Q1 2024", created_at: "2024-04-01" },
      { report_uid: "r-2", title: "Q2 2024", created_at: "2024-07-01" },
    ];
    useReportingStore.getState().setReports(reports);
    expect(useReportingStore.getState().reports).toHaveLength(2);
  });

  it("sets current report", () => {
    const report = {
      report_uid: "r-1",
      attribution: { by_strategy: [] },
      monthly: [],
    };
    useReportingStore.getState().setCurrentReport(report);
    expect(useReportingStore.getState().currentReport).toEqual(report);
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
});
