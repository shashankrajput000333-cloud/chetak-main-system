/**
 * Tests for risk API Zod schemas.
 */
import { describe, it, expect } from "vitest";
import { z } from "zod";

const VaRResponseSchema = z.object({
  var_amount: z.number(),
  confidence: z.number(),
  horizon_days: z.number(),
  method: z.string().optional(),
});

const StressTestResponseSchema = z.object({
  results: z.array(
    z.object({
      name: z.string(),
      shock_pct: z.number(),
      impact: z.number(),
    })
  ),
});

const ConcentrationResponseSchema = z.object({
  hhi: z.number(),
  top_holdings: z.array(
    z.object({
      symbol: z.string(),
      weight: z.number(),
    })
  ),
});

describe("Risk API Schemas", () => {
  describe("VaRResponseSchema", () => {
    it("validates correct VaR response", () => {
      const valid = {
        var_amount: 125_000,
        confidence: 0.99,
        horizon_days: 1,
      };
      expect(() => VaRResponseSchema.parse(valid)).not.toThrow();
    });

    it("allows optional method field", () => {
      const valid = {
        var_amount: 125_000,
        confidence: 0.99,
        horizon_days: 1,
        method: "historical",
      };
      expect(() => VaRResponseSchema.parse(valid)).not.toThrow();
    });

    it("rejects missing required fields", () => {
      const invalid = { var_amount: 125_000 };
      expect(() => VaRResponseSchema.parse(invalid)).toThrow();
    });
  });

  describe("StressTestResponseSchema", () => {
    it("validates correct stress test response", () => {
      const valid = {
        results: [
          { name: "Market crash", shock_pct: -20.0, impact: -200_000 },
          { name: "Bull rally", shock_pct: 15.0, impact: 150_000 },
        ],
      };
      expect(() => StressTestResponseSchema.parse(valid)).not.toThrow();
    });
  });

  describe("ConcentrationResponseSchema", () => {
    it("validates correct concentration response", () => {
      const valid = {
        hhi: 0.35,
        top_holdings: [
          { symbol: "NSE:RELIANCE-EQ", weight: 0.25 },
          { symbol: "NSE:TCS-EQ", weight: 0.20 },
        ],
      };
      expect(() => ConcentrationResponseSchema.parse(valid)).not.toThrow();
    });
  });
});
