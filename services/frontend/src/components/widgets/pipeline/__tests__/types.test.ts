import { describe, it, expect } from "vitest";
import {
  TASK_DEFINITIONS,
  getTaskDefinitionMap,
  GROUP_LABELS,
  GROUP_COLORS,
  STATUS_COLORS,
  STATUS_BG_COLORS,
} from "../types";

describe("Pipeline Task Definitions", () => {
  it("has 27 task definitions", () => {
    expect(TASK_DEFINITIONS.length).toBe(27);
  });

  it("all tasks have required fields", () => {
    for (const task of TASK_DEFINITIONS) {
      expect(task.taskName).toBeTruthy();
      expect(task.label).toBeTruthy();
      expect(task.schedule).toBeTruthy();
      expect(task.queue).toBeTruthy();
      expect(task.group).toBeTruthy();
      expect(Array.isArray(task.dependsOn)).toBe(true);
    }
  });

  it("all task names are unique", () => {
    const names = TASK_DEFINITIONS.map((t) => t.taskName);
    expect(new Set(names).size).toBe(names.length);
  });

  it("all dependency references point to existing tasks", () => {
    const taskNames = new Set(TASK_DEFINITIONS.map((t) => t.taskName));
    for (const task of TASK_DEFINITIONS) {
      for (const dep of task.dependsOn) {
        expect(taskNames.has(dep)).toBe(true);
      }
    }
  });

  it("covers all 5 task groups", () => {
    const groups = new Set(TASK_DEFINITIONS.map((t) => t.group));
    expect(groups.has("pre_market")).toBe(true);
    expect(groups.has("market_hours")).toBe(true);
    expect(groups.has("post_market")).toBe(true);
    expect(groups.has("evening")).toBe(true);
    expect(groups.has("maintenance")).toBe(true);
  });

  it("getTaskDefinitionMap returns a Map with all tasks", () => {
    const map = getTaskDefinitionMap();
    expect(map.size).toBe(TASK_DEFINITIONS.length);
    expect(map.get("worker.sync_instruments")).toBeDefined();
    expect(map.get("worker.sync_instruments")?.label).toBe("Instrument Sync");
  });
});

describe("Pipeline Color Constants", () => {
  it("has labels for all groups", () => {
    expect(Object.keys(GROUP_LABELS).length).toBe(5);
  });

  it("has colors for all groups", () => {
    expect(Object.keys(GROUP_COLORS).length).toBe(5);
  });

  it("has colors for all statuses", () => {
    expect(Object.keys(STATUS_COLORS).length).toBe(6);
    expect(STATUS_COLORS.completed).toBeTruthy();
    expect(STATUS_COLORS.failed).toBeTruthy();
    expect(STATUS_COLORS.running).toBeTruthy();
    expect(STATUS_COLORS.skipped).toBeTruthy();
    expect(STATUS_COLORS.revoked).toBeTruthy();
    expect(STATUS_COLORS.pending).toBeTruthy();
  });

  it("has bg colors for all statuses", () => {
    expect(Object.keys(STATUS_BG_COLORS).length).toBe(6);
  });
});
