import { describe, it, expect } from "vitest";
import {
  CONDITION_BLOCKS,
  ACTION_BLOCKS,
  EXIT_BLOCKS,
  ALL_BLOCKS,
  getBlockDefinition,
  CATEGORY_COLORS,
} from "../blockDefinitions";

describe("blockDefinitions", () => {
  it("defines 7 condition blocks", () => {
    expect(CONDITION_BLOCKS).toHaveLength(7);
    expect(CONDITION_BLOCKS.every((b) => b.category === "condition")).toBe(true);
  });

  it("defines 2 action blocks", () => {
    expect(ACTION_BLOCKS).toHaveLength(2);
    expect(ACTION_BLOCKS.every((b) => b.category === "action")).toBe(true);
  });

  it("defines 4 exit blocks", () => {
    expect(EXIT_BLOCKS).toHaveLength(4);
    expect(EXIT_BLOCKS.every((b) => b.category === "exit")).toBe(true);
  });

  it("ALL_BLOCKS contains all categories", () => {
    expect(ALL_BLOCKS).toHaveLength(13); // 7 + 2 + 4
    expect(ALL_BLOCKS.filter((b) => b.category === "condition")).toHaveLength(7);
    expect(ALL_BLOCKS.filter((b) => b.category === "action")).toHaveLength(2);
    expect(ALL_BLOCKS.filter((b) => b.category === "exit")).toHaveLength(4);
  });

  it("all blocks have unique types", () => {
    const types = ALL_BLOCKS.map((b) => b.type);
    const uniqueTypes = new Set(types);
    expect(uniqueTypes.size).toBe(types.length);
  });

  it("all blocks have at least one param", () => {
    for (const block of ALL_BLOCKS) {
      expect(block.params.length).toBeGreaterThanOrEqual(1);
    }
  });

  it("all params have valid default values", () => {
    for (const block of ALL_BLOCKS) {
      for (const param of block.params) {
        expect(param.defaultValue).toBeDefined();
        if (param.type === "number") {
          expect(typeof param.defaultValue).toBe("number");
        }
        if (param.type === "select") {
          expect(param.options).toBeDefined();
          expect(param.options!.includes(String(param.defaultValue))).toBe(true);
        }
      }
    }
  });

  it("getBlockDefinition finds existing block", () => {
    const rsi = getBlockDefinition("rsi_check");
    expect(rsi).toBeDefined();
    expect(rsi!.label).toBe("RSI Check");
    expect(rsi!.category).toBe("condition");
  });

  it("getBlockDefinition returns undefined for unknown block", () => {
    expect(getBlockDefinition("nonexistent")).toBeUndefined();
  });

  it("CATEGORY_COLORS has all three categories", () => {
    expect(CATEGORY_COLORS.condition).toBeDefined();
    expect(CATEGORY_COLORS.action).toBeDefined();
    expect(CATEGORY_COLORS.exit).toBeDefined();
  });

  it("each category color has bg, border, text, handle", () => {
    for (const [, colors] of Object.entries(CATEGORY_COLORS)) {
      expect(colors.bg).toBeDefined();
      expect(colors.border).toBeDefined();
      expect(colors.text).toBeDefined();
      expect(colors.handle).toBeDefined();
    }
  });
});
