import { describe, it, expect } from "vitest";
import { widgetRegistry, getWidgetsByCategory, CATEGORY_LABELS } from "./widget-registry";

describe("widgetRegistry", () => {
  it("should have all core widgets registered", () => {
    const coreWidgets = ["equity", "pnl", "strategies", "risk", "chart", "watchlist", "positions", "orders", "activity"];
    for (const id of coreWidgets) {
      expect(widgetRegistry.has(id)).toBe(true);
    }
  });

  it("should have new widgets registered", () => {
    expect(widgetRegistry.has("signals")).toBe(true);
    expect(widgetRegistry.has("session-timer")).toBe(true);
    expect(widgetRegistry.has("margin-gauge")).toBe(true);
  });

  it("should have valid definitions for all widgets", () => {
    for (const [id, def] of widgetRegistry) {
      expect(def.id).toBe(id);
      expect(def.title).toBeTruthy();
      expect(def.icon).toBeDefined();
      expect(def.category).toBeTruthy();
      expect(def.defaultSize.w).toBeGreaterThan(0);
      expect(def.defaultSize.h).toBeGreaterThan(0);
      expect(def.minSize.w).toBeGreaterThan(0);
      expect(def.minSize.h).toBeGreaterThan(0);
      expect(def.component).toBeDefined();
    }
  });

  it("should group widgets by category", () => {
    const grouped = getWidgetsByCategory();
    expect(grouped.size).toBeGreaterThan(0);
    for (const [category, widgets] of grouped) {
      expect(CATEGORY_LABELS[category]).toBeDefined();
      expect(widgets.length).toBeGreaterThan(0);
    }
  });

  it("should have market-overview widget registered with correct metadata", () => {
    expect(widgetRegistry.has("market-overview")).toBe(true);
    const def = widgetRegistry.get("market-overview")!;
    expect(def.category).toBe("market");
    expect(def.icon).toBeDefined();
  });
});
