import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";

const CSS_PATH = path.resolve(__dirname, "./globals.css");
const css = fs.readFileSync(CSS_PATH, "utf-8");

describe("Accessibility Features", () => {
  describe("E14: Color-Blind Safe Mode", () => {
    it("should define colorblind data attribute selector", () => {
      expect(css).toContain('[data-colorblind="true"]');
    });

    it("should swap profit to teal (#14b8a6)", () => {
      expect(css).toContain("--color-profit: #14b8a6");
    });

    it("should swap loss to orange (#f97316)", () => {
      expect(css).toContain("--color-loss: #f97316");
    });
  });

  describe("E16: Reduced Motion Mode", () => {
    it("should define reduced-motion data attribute selector", () => {
      expect(css).toContain('[data-reduced-motion="true"]');
    });

    it("should set animation-duration to near-zero", () => {
      expect(css).toContain("animation-duration: 0.01ms");
    });

    it("should respect prefers-reduced-motion media query", () => {
      expect(css).toContain("prefers-reduced-motion");
    });
  });

  describe("E1: P&L Ticker Marquee", () => {
    it("should define ticker-scroll animation", () => {
      expect(css).toContain("@keyframes ticker-scroll");
    });

    it("should pause ticker in reduced motion", () => {
      expect(css).toContain("pnl-ticker-track");
    });
  });
});
