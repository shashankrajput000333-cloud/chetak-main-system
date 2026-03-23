import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { cycleDensity } from "../useDensity";

// We test the pure cycleDensity function and the density attribute behavior
// The hook itself is a thin wrapper over the store + DOM effect

describe("cycleDensity", () => {
  it("cycles compact -> normal", () => {
    expect(cycleDensity("compact")).toBe("normal");
  });

  it("cycles normal -> relaxed", () => {
    expect(cycleDensity("normal")).toBe("relaxed");
  });

  it("cycles relaxed -> compact", () => {
    expect(cycleDensity("relaxed")).toBe("compact");
  });
});

describe("useDensity hook integration", () => {
  beforeEach(() => {
    document.documentElement.removeAttribute("data-density");
  });

  it("sets data-density attribute on document root", async () => {
    // Import hook after mocking
    const { useUIStore } = await import("@/stores/ui.store");
    const { useDensity } = await import("../useDensity");

    // Set density to compact
    act(() => {
      useUIStore.getState().setDensity("compact");
    });

    renderHook(() => useDensity());

    expect(document.documentElement.getAttribute("data-density")).toBe(
      "compact",
    );
  });
});
