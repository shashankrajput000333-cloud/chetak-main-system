import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";

// Read App.tsx source to verify route completeness
const APP_PATH = path.resolve(__dirname, "./App.tsx");
const source = fs.readFileSync(APP_PATH, "utf-8");

/**
 * All 26 routes that must exist in App.tsx for v3.0
 * (excluding /register which is auth-only)
 */
const EXPECTED_ROUTES = [
  // Zone 1: Monitor
  "/",              // Command Center (index route)
  "/strategies",
  "/strategies/:id",
  "/market",
  "/trading",
  // Zone 2: Performance
  "/analytics",
  "/reports",
  "/journal",
  // Zone 3: Intelligence
  "/ml",
  "/autonomous",
  "/intelligence",
  "/sentiment",
  "/walk-forward",
  "/monte-carlo",
  // Zone 4: System
  "/risk",
  "/system",
  "/options",
  "/brokers",
  "/audit",
  // Zone 5: Simulate
  "/backtest",
  "/backtest/portfolio",
  "/backtest/stress",
  "/backtest/ml",
  "/scanner",
  // Always visible
  "/chat",
  // Auth
  "/login",
];

describe("Route Map Completeness — v3.0", () => {
  EXPECTED_ROUTES.forEach((route) => {
    if (route === "/") {
      it("should have index route for Command Center", () => {
        expect(source).toContain("Route index");
      });
    } else {
      it(`should have route for ${route}`, () => {
        // Auth routes use full path="/login", app routes use path="trading"
        const withSlash = `path="${route}"`;
        const withoutSlash = `path="${route.slice(1)}"`;
        expect(source.includes(withSlash) || source.includes(withoutSlash)).toBe(true);
      });
    }
  });

  it("should have 26 expected routes", () => {
    expect(EXPECTED_ROUTES).toHaveLength(26);
  });

  it("should NOT have orchestrator route (removed in v3.0)", () => {
    expect(source).not.toContain('path="orchestrator"');
  });

  it("should NOT have simulation route (split into backtest/* in v3.0)", () => {
    expect(source).not.toContain('path="simulation"');
  });

  it("should lazy-load all page components", () => {
    // Count lazy imports (both inline and multi-line patterns)
    const lazyCount = (source.match(/lazy\(/g) || []).length;
    // At minimum: AppShell + 2 auth + 25 app pages = 28
    expect(lazyCount).toBeGreaterThanOrEqual(28);
  });

  it("should import new page stubs", () => {
    expect(source).toContain("MarketPulsePage");
    expect(source).toContain("AutonomousHubPage");
    expect(source).toContain("SentimentPage");
    expect(source).toContain("SystemHealthPage");
    expect(source).toContain("BacktestResultsPage");
    expect(source).toContain("ScannerResultsPage");
  });
});
