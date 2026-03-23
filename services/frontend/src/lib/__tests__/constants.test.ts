import { describe, it, expect } from "vitest";
import { getMarketSession, secondsToMarketClose, NAV_ITEMS } from "../constants";

describe("getMarketSession", () => {
  it("returns pre-market at 09:05 IST (03:35 UTC)", () => {
    const date = new Date("2026-03-23T03:35:00Z");
    expect(getMarketSession(date)).toBe("pre-market");
  });

  it("returns open at 10:00 IST (04:30 UTC)", () => {
    const date = new Date("2026-03-23T04:30:00Z");
    expect(getMarketSession(date)).toBe("open");
  });

  it("returns post-market at 15:45 IST (10:15 UTC)", () => {
    const date = new Date("2026-03-23T10:15:00Z");
    expect(getMarketSession(date)).toBe("post-market");
  });

  it("returns closed at 16:30 IST (11:00 UTC)", () => {
    const date = new Date("2026-03-23T11:00:00Z");
    expect(getMarketSession(date)).toBe("closed");
  });

  it("returns closed at 08:00 IST (02:30 UTC)", () => {
    const date = new Date("2026-03-23T02:30:00Z");
    expect(getMarketSession(date)).toBe("closed");
  });
});

describe("secondsToMarketClose", () => {
  it("returns 0 after market close", () => {
    const date = new Date("2026-03-23T11:00:00Z"); // 16:30 IST
    expect(secondsToMarketClose(date)).toBe(0);
  });

  it("returns remaining seconds during market hours", () => {
    // 14:30 IST = 09:00 UTC, market closes 15:30 IST = 60 minutes remaining
    const date = new Date("2026-03-23T09:00:00Z");
    const remaining = secondsToMarketClose(date);
    expect(remaining).toBeGreaterThan(3500);
    expect(remaining).toBeLessThanOrEqual(3600);
  });
});

describe("NAV_ITEMS", () => {
  it("has 13 navigation items", () => {
    expect(NAV_ITEMS).toHaveLength(13);
  });

  it("first item is Dashboard at /", () => {
    expect(NAV_ITEMS[0].id).toBe("dashboard");
    expect(NAV_ITEMS[0].path).toBe("/");
  });

  it("all items have required fields", () => {
    for (const item of NAV_ITEMS) {
      expect(item.id).toBeTruthy();
      expect(item.label).toBeTruthy();
      expect(item.path).toBeTruthy();
      expect(item.icon).toBeTruthy();
    }
  });

  it("all paths are unique", () => {
    const paths = NAV_ITEMS.map((n) => n.path);
    expect(new Set(paths).size).toBe(paths.length);
  });
});
