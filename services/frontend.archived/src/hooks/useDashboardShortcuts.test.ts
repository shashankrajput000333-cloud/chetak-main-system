import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook } from "@testing-library/react";
import { useDashboardShortcuts } from "./useDashboardShortcuts";
import { useUIStore } from "@/stores/uiStore";

describe("useDashboardShortcuts", () => {
  beforeEach(() => {
    useUIStore.setState({ density: "normal", linkedSymbol: "RELIANCE" });
  });

  it("should toggle density on Ctrl+Shift+D", () => {
    renderHook(() => useDashboardShortcuts());
    document.dispatchEvent(
      new KeyboardEvent("keydown", {
        key: "d",
        ctrlKey: true,
        shiftKey: true,
        bubbles: true,
      }),
    );
    expect(useUIStore.getState().density).toBe("relaxed");
  });

  it("should clear linked symbol on Escape", () => {
    renderHook(() => useDashboardShortcuts());
    document.dispatchEvent(
      new KeyboardEvent("keydown", { key: "Escape", bubbles: true }),
    );
    expect(useUIStore.getState().linkedSymbol).toBeNull();
  });

  it("should call workspace change on Ctrl+1", () => {
    const onWorkspaceChange = vi.fn();
    renderHook(() => useDashboardShortcuts(onWorkspaceChange));
    document.dispatchEvent(
      new KeyboardEvent("keydown", {
        key: "1",
        ctrlKey: true,
        bubbles: true,
      }),
    );
    expect(onWorkspaceChange).toHaveBeenCalledWith("default");
  });
});
