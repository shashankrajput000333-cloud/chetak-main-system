import { describe, it, expect } from "vitest";
import {
  getWidget,
  getWidgetsByCategory,
  getAllWidgetIds,
  getAllWidgets,
  isWidgetRegistered,
} from "../widget-registry";

describe("widget-registry", () => {
  it("has at least 25 registered widgets", () => {
    expect(getAllWidgetIds().length).toBeGreaterThanOrEqual(25);
  });

  it("returns a widget by ID", () => {
    const kpi = getWidget("kpi-cards");
    expect(kpi).toBeDefined();
    expect(kpi!.title).toBe("KPI Summary");
    expect(kpi!.category).toBe("trading");
  });

  it("returns undefined for unknown ID", () => {
    expect(getWidget("nonexistent")).toBeUndefined();
  });

  it("filters widgets by category", () => {
    const trading = getWidgetsByCategory("trading");
    expect(trading.length).toBeGreaterThanOrEqual(5);
    expect(trading.every((w) => w.category === "trading")).toBe(true);
  });

  it("returns analytics widgets", () => {
    const analytics = getWidgetsByCategory("analytics");
    expect(analytics.length).toBeGreaterThanOrEqual(4);
    expect(analytics.every((w) => w.category === "analytics")).toBe(true);
  });

  it("returns risk widgets", () => {
    const risk = getWidgetsByCategory("risk");
    expect(risk.length).toBeGreaterThanOrEqual(4);
    expect(risk.every((w) => w.category === "risk")).toBe(true);
  });

  it("returns ML widgets", () => {
    const ml = getWidgetsByCategory("ml");
    expect(ml.length).toBeGreaterThanOrEqual(3);
    expect(ml.every((w) => w.category === "ml")).toBe(true);
  });

  it("checks if widget is registered", () => {
    expect(isWidgetRegistered("equity-curve")).toBe(true);
    expect(isWidgetRegistered("nonexistent")).toBe(false);
  });

  it("all widgets have required fields", () => {
    for (const widget of getAllWidgets()) {
      expect(widget.id).toBeTruthy();
      expect(widget.title).toBeTruthy();
      expect(widget.category).toBeTruthy();
      expect(widget.component).toBeDefined();
      expect(widget.defaultSize).toBeDefined();
      expect(widget.defaultSize.w).toBeGreaterThan(0);
      expect(widget.defaultSize.h).toBeGreaterThan(0);
    }
  });

  it("widget IDs are unique", () => {
    const ids = getAllWidgetIds();
    const unique = new Set(ids);
    expect(unique.size).toBe(ids.length);
  });
});
