/**
 * Tests for options API Zod schemas.
 */
import { describe, it, expect } from "vitest";
import { z } from "zod";

// Inline schema definitions matching the API module for isolated testing
const GreeksResponseSchema = z.object({
  delta: z.number(),
  gamma: z.number(),
  theta: z.number(),
  vega: z.number(),
  rho: z.number(),
  price: z.number(),
});

const PayoffResponseSchema = z.object({
  payoff_points: z.array(
    z.object({
      spot: z.number(),
      pnl: z.number(),
    })
  ),
});

describe("Options API Schemas", () => {
  describe("GreeksResponseSchema", () => {
    it("validates a correct greeks response", () => {
      const valid = {
        delta: 0.52,
        gamma: 0.018,
        theta: -14.5,
        vega: 22.3,
        rho: 4.8,
        price: 245.0,
      };
      expect(() => GreeksResponseSchema.parse(valid)).not.toThrow();
    });

    it("rejects missing fields", () => {
      const invalid = { delta: 0.5 };
      expect(() => GreeksResponseSchema.parse(invalid)).toThrow();
    });

    it("rejects non-numeric values", () => {
      const invalid = {
        delta: "0.5",
        gamma: 0.02,
        theta: -15,
        vega: 25,
        rho: 5,
        price: 250,
      };
      expect(() => GreeksResponseSchema.parse(invalid)).toThrow();
    });
  });

  describe("PayoffResponseSchema", () => {
    it("validates correct payoff response", () => {
      const valid = {
        payoff_points: [
          { spot: 19000, pnl: -250 },
          { spot: 20000, pnl: 0 },
          { spot: 21000, pnl: 750 },
        ],
      };
      expect(() => PayoffResponseSchema.parse(valid)).not.toThrow();
    });

    it("validates empty payoff points", () => {
      const valid = { payoff_points: [] };
      expect(() => PayoffResponseSchema.parse(valid)).not.toThrow();
    });
  });
});
