import { describe, it, expect } from "vitest";
import {
  formatINR,
  formatINRDecimal,
  formatPercent,
  formatCompact,
  formatPnL,
  formatDuration,
  formatTimeAgo,
} from "./formatters";

describe("formatters", () => {
  it("formatINR formats without decimals", () => {
    expect(formatINR(123456)).toContain("1,23,456");
  });

  it("formatINRDecimal formats with 2 decimals", () => {
    const result = formatINRDecimal(1234.56);
    expect(result).toContain("1,234.56");
  });

  it("formatPercent adds % suffix", () => {
    expect(formatPercent(12.34)).toBe("12.34%");
  });

  it("formatCompact handles lakhs", () => {
    expect(formatCompact(150000)).toBe("1.5L");
  });

  it("formatCompact handles crores", () => {
    expect(formatCompact(25000000)).toBe("2.5Cr");
  });

  it("formatCompact handles thousands", () => {
    expect(formatCompact(5000)).toBe("5.0K");
  });

  it("formatCompact handles negatives", () => {
    expect(formatCompact(-200000)).toBe("-2.0L");
  });

  it("formatPnL adds + prefix for positive", () => {
    const result = formatPnL(500);
    expect(result).toContain("+");
  });

  it("formatPnL uses - for negative", () => {
    const result = formatPnL(-500);
    expect(result).toContain("-");
  });

  it("formatDuration formats hours", () => {
    expect(formatDuration(3661)).toBe("1h 1m 1s");
  });

  it("formatDuration formats minutes only", () => {
    expect(formatDuration(125)).toBe("2m 5s");
  });

  it("formatDuration formats seconds only", () => {
    expect(formatDuration(45)).toBe("45s");
  });

  it("formatTimeAgo shows seconds", () => {
    const now = Date.now();
    expect(formatTimeAgo(now - 30000)).toBe("30s ago");
  });

  it("formatTimeAgo shows minutes", () => {
    const now = Date.now();
    expect(formatTimeAgo(now - 300000)).toBe("5m ago");
  });
});
