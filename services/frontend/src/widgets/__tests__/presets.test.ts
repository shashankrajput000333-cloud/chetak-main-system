import { describe, it, expect } from "vitest";
import {
  WORKSPACE_PRESETS,
  getPreset,
  getPresetIds,
} from "../presets";
import { isWidgetRegistered } from "../widget-registry";

describe("Workspace Presets", () => {
  it("has 7 workspace presets", () => {
    expect(getPresetIds()).toHaveLength(7);
  });

  it("has expected preset names", () => {
    expect(getPresetIds()).toEqual([
      "trading",
      "analytics",
      "risk",
      "ml",
      "simulation",
      "operations",
      "custom",
    ]);
  });

  it("each preset has name, shortcut, and widgets", () => {
    for (const preset of Object.values(WORKSPACE_PRESETS)) {
      expect(preset.name).toBeTruthy();
      expect(preset.shortcut).toMatch(/^Ctrl\+\d$/);
      expect(Array.isArray(preset.widgets)).toBe(true);
    }
  });

  it("all widget IDs in presets are registered (except custom)", () => {
    for (const [presetId, preset] of Object.entries(WORKSPACE_PRESETS)) {
      if (presetId === "custom") continue;
      for (const widgetId of preset.widgets) {
        expect(
          isWidgetRegistered(widgetId),
          `Widget "${widgetId}" in preset "${presetId}" is not registered`,
        ).toBe(true);
      }
    }
  });

  it("getPreset returns correct preset", () => {
    const trading = getPreset("trading");
    expect(trading?.name).toBe("Trading");
    expect(trading?.widgets.length).toBeGreaterThan(0);
  });

  it("getPreset returns undefined for unknown preset", () => {
    expect(getPreset("nonexistent")).toBeUndefined();
  });

  it("trading preset has 8 widgets", () => {
    expect(WORKSPACE_PRESETS.trading.widgets).toHaveLength(8);
  });

  it("analytics preset has 9 widgets", () => {
    expect(WORKSPACE_PRESETS.analytics.widgets).toHaveLength(9);
  });

  it("risk preset has 9 widgets", () => {
    expect(WORKSPACE_PRESETS.risk.widgets).toHaveLength(9);
  });

  it("ml preset has 8 widgets", () => {
    expect(WORKSPACE_PRESETS.ml.widgets).toHaveLength(8);
  });

  it("simulation preset has 12 widgets", () => {
    expect(WORKSPACE_PRESETS.simulation.widgets).toHaveLength(12);
  });

  it("operations preset has 4 widgets", () => {
    expect(WORKSPACE_PRESETS.operations.widgets).toHaveLength(4);
  });

  it("custom preset starts empty", () => {
    expect(WORKSPACE_PRESETS.custom.widgets).toHaveLength(0);
  });
});
