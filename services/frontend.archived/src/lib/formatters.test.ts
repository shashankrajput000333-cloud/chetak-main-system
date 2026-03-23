/**
 * Tests for Indian market formatters.
 */
import { describe, it, expect } from "vitest";
import {
  formatINR,
  formatINRDecimal,
  formatIndianNumber,
  formatPercent,
  paisaToRupees,
  formatCompact,
  formatISTTime,
  formatISTDate,
} from "./formatters";

describe("formatINR", () => {
  it("should format positive values with ₹ prefix", () => {
    const result = formatINR(123456);
    expect(result).toContain("₹");
    expect(result).toContain("1,23,456");
  });

  it("should format zero", () => {
    const result = formatINR(0);
    expect(result).toContain("₹");
    expect(result).toContain("0");
  });

  it("should format negative values", () => {
    const result = formatINR(-50000);
    expect(result).toContain("50,000");
  });

  it("should use en-IN grouping (lakhs/crores)", () => {
    const result = formatINR(10000000);
    expect(result).toContain("1,00,00,000");
  });
});

describe("formatINRDecimal", () => {
  it("should include 2 decimal places", () => {
    const result = formatINRDecimal(2500.5);
    expect(result).toContain("2,500.50");
  });
});

describe("formatIndianNumber", () => {
  it("should format without currency symbol", () => {
    const result = formatIndianNumber(123456);
    expect(result).not.toContain("₹");
    expect(result).toContain("1,23,456");
  });
});

describe("formatPercent", () => {
  it("should format as percentage with 2 decimals", () => {
    expect(formatPercent(12.345)).toBe("12.35%");
  });

  it("should format zero", () => {
    expect(formatPercent(0)).toBe("0.00%");
  });
});

describe("paisaToRupees", () => {
  it("should divide by 100 and format as INR", () => {
    const result = paisaToRupees(285050);
    expect(result).toContain("₹");
    expect(result).toContain("2,850.50");
  });
});

describe("formatCompact", () => {
  it("should format crores", () => {
    expect(formatCompact(1_50_00_000)).toBe("1.5Cr");
  });

  it("should format lakhs", () => {
    expect(formatCompact(2_50_000)).toBe("2.5L");
  });

  it("should format thousands", () => {
    expect(formatCompact(5_500)).toBe("5.5K");
  });

  it("should format small numbers directly", () => {
    expect(formatCompact(999)).toBe("999");
  });

  it("should handle negative values", () => {
    expect(formatCompact(-1_00_000)).toBe("-1.0L");
  });
});

describe("formatISTTime", () => {
  it("should format ISO string to IST time", () => {
    // 2026-02-26T05:02:15Z is 10:32:15 IST
    const result = formatISTTime("2026-02-26T05:02:15Z");
    expect(result).toMatch(/\d{2}:\d{2}:\d{2}/);
  });
});

describe("formatISTDate", () => {
  it("should format ISO string to IST date", () => {
    const result = formatISTDate("2026-02-26T05:02:15Z");
    expect(result).toContain("Feb");
    expect(result).toContain("2026");
  });
});
