import { describe, it, expect } from "vitest";
import fs from "fs";
import path from "path";

const CSS_PATH = path.resolve(__dirname, "./globals.css");
const css = fs.readFileSync(CSS_PATH, "utf-8");

describe("Institutional Navy Theme", () => {
  it("should use navy background (#0a0e17)", () => {
    expect(css).toContain("--color-background: #0a0e17");
  });

  it("should use elevated card surface (#111827)", () => {
    expect(css).toContain("--color-card: #111827");
  });

  it("should use blue accent instead of indigo (#3b82f6)", () => {
    expect(css).toContain("--color-primary: #3b82f6");
  });

  it("should use emerald green for profit (#10b981)", () => {
    expect(css).toContain("--color-profit: #10b981");
  });

  it("should use red for losses (#ef4444)", () => {
    expect(css).toContain("--color-loss: #ef4444");
  });

  it("should use amber for warnings (#f59e0b)", () => {
    expect(css).toContain("--color-warn: #f59e0b");
  });

  it("should use hot pink for critical alerts (#ff1493)", () => {
    expect(css).toContain("--color-critical: #ff1493");
  });

  it("should use navy sidebar (#0b1120)", () => {
    expect(css).toContain("--color-sidebar: #0b1120");
  });

  it("should have hover state token (#1e3a5f)", () => {
    expect(css).toContain("--color-hover: #1e3a5f");
  });

  it("should retain density system variables", () => {
    expect(css).toContain("--density-spacing");
    expect(css).toContain('[data-density="compact"]');
    expect(css).toContain('[data-density="relaxed"]');
  });
});
