import { describe, it, expect } from "vitest";
import {
  formatINR,
  formatINRDecimal,
  formatPercent,
  formatCompact,
  formatPnL,
  formatDuration,
  formatTimeAgo,
} from "../formatters";

describe("formatINR", () => {
  it("formats zero", () => {
    expect(formatINR(0)).toContain("0");
  });

  it("formats lakhs with Indian grouping", () => {
    const result = formatINR(123456);
    expect(result).toContain("1,23,456");
  });

  it("formats crores", () => {
    const result = formatINR(10000000);
    expect(result).toContain("1,00,00,000");
  });

  it("includes INR symbol", () => {
    expect(formatINR(100)).toMatch(/₹/);
  });
});

describe("formatINRDecimal", () => {
  it("includes two decimal places", () => {
    const result = formatINRDecimal(123.4);
    expect(result).toContain("123.40");
  });
});

describe("formatPercent", () => {
  it("formats percentage with two decimals", () => {
    expect(formatPercent(12.345)).toBe("12.35%");
  });

  it("formats negative percentage", () => {
    expect(formatPercent(-3.1)).toBe("-3.10%");
  });
});

describe("formatCompact", () => {
  it("formats crores", () => {
    expect(formatCompact(15000000)).toBe("1.5Cr");
  });

  it("formats lakhs", () => {
    expect(formatCompact(250000)).toBe("2.5L");
  });

  it("formats thousands", () => {
    expect(formatCompact(4500)).toBe("4.5K");
  });

  it("formats small numbers", () => {
    expect(formatCompact(42)).toBe("42");
  });

  it("handles negative values", () => {
    expect(formatCompact(-250000)).toBe("-2.5L");
  });
});

describe("formatPnL", () => {
  it("adds + prefix for positive", () => {
    expect(formatPnL(1000)).toMatch(/^\+/);
  });

  it("keeps - prefix for negative", () => {
    const result = formatPnL(-500);
    expect(result).toMatch(/-/);
  });

  it("formats zero as positive", () => {
    expect(formatPnL(0)).toMatch(/^\+/);
  });
});

describe("formatDuration", () => {
  it("formats seconds only", () => {
    expect(formatDuration(45)).toBe("45s");
  });

  it("formats minutes and seconds", () => {
    expect(formatDuration(125)).toBe("2m 5s");
  });

  it("formats hours, minutes, seconds", () => {
    expect(formatDuration(3661)).toBe("1h 1m 1s");
  });
});

describe("formatTimeAgo", () => {
  it("formats seconds ago", () => {
    const now = Date.now();
    expect(formatTimeAgo(now - 30000)).toBe("30s ago");
  });

  it("formats minutes ago", () => {
    const now = Date.now();
    expect(formatTimeAgo(now - 120000)).toBe("2m ago");
  });

  it("formats hours ago", () => {
    const now = Date.now();
    expect(formatTimeAgo(now - 7200000)).toBe("2h ago");
  });
});
