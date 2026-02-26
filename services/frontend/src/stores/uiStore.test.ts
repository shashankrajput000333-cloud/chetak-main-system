import { describe, it, expect, beforeEach } from "vitest";
import { useUIStore } from "./uiStore";

describe("uiStore", () => {
  beforeEach(() => {
    // Reset store to defaults
    useUIStore.setState({
      density: "normal",
      activeWorkspace: "default",
      linkedSymbol: null,
    });
  });

  it("should have correct default values", () => {
    const state = useUIStore.getState();
    expect(state.density).toBe("normal");
    expect(state.activeWorkspace).toBe("default");
    expect(state.linkedSymbol).toBeNull();
  });

  it("should set density", () => {
    useUIStore.getState().setDensity("compact");
    expect(useUIStore.getState().density).toBe("compact");

    useUIStore.getState().setDensity("relaxed");
    expect(useUIStore.getState().density).toBe("relaxed");
  });

  it("should set active workspace", () => {
    useUIStore.getState().setActiveWorkspace("trading");
    expect(useUIStore.getState().activeWorkspace).toBe("trading");
  });

  it("should set linked symbol", () => {
    useUIStore.getState().setLinkedSymbol("RELIANCE");
    expect(useUIStore.getState().linkedSymbol).toBe("RELIANCE");
  });

  it("should clear linked symbol", () => {
    useUIStore.getState().setLinkedSymbol("RELIANCE");
    useUIStore.getState().setLinkedSymbol(null);
    expect(useUIStore.getState().linkedSymbol).toBeNull();
  });
});
