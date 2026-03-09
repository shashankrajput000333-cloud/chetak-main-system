import { describe, it, expect } from "vitest";
import { getMarketSession, TabType, TAB_REGISTRY } from "./constants";

describe("getMarketSession", () => {
  it("returns open during market hours (10:00 IST)", () => {
    // 10:00 IST = 04:30 UTC
    const date = new Date(Date.UTC(2026, 2, 9, 4, 30));
    expect(getMarketSession(date)).toBe("open");
  });

  it("returns closed outside market hours (20:00 IST)", () => {
    // 20:00 IST = 14:30 UTC
    const date = new Date(Date.UTC(2026, 2, 9, 14, 30));
    expect(getMarketSession(date)).toBe("closed");
  });

  it("returns pre-market at 09:05 IST", () => {
    // 09:05 IST = 03:35 UTC
    const date = new Date(Date.UTC(2026, 2, 9, 3, 35));
    expect(getMarketSession(date)).toBe("pre-market");
  });

  it("returns post-market at 15:35 IST", () => {
    // 15:35 IST = 10:05 UTC
    const date = new Date(Date.UTC(2026, 2, 9, 10, 5));
    expect(getMarketSession(date)).toBe("post-market");
  });
});

describe("TAB_REGISTRY", () => {
  it("has all TabType entries", () => {
    const tabTypes = Object.values(TabType);
    for (const type of tabTypes) {
      expect(TAB_REGISTRY[type]).toBeDefined();
      expect(TAB_REGISTRY[type].label).toBeTruthy();
      expect(TAB_REGISTRY[type].icon).toBeTruthy();
    }
  });

  it("Dashboard is not closeable", () => {
    expect(TAB_REGISTRY[TabType.Dashboard].closeable).toBe(false);
  });

  it("other tabs are closeable", () => {
    expect(TAB_REGISTRY[TabType.Strategies].closeable).toBe(true);
    expect(TAB_REGISTRY[TabType.Risk].closeable).toBe(true);
  });
});
