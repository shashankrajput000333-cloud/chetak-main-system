import { describe, it, expect, vi } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useStrategyNav } from "./useStrategyNav";

const mockNavigate = vi.fn();
vi.mock("react-router-dom", async () => {
  const actual = await vi.importActual("react-router-dom");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

function fireKey(key: string) {
  document.dispatchEvent(new KeyboardEvent("keydown", { key, bubbles: true }));
}

describe("useStrategyNav (E3 Keyboard Navigation)", () => {
  const ids = ["strat-1", "strat-2", "strat-3"];

  it("should start with no selection", () => {
    const { result } = renderHook(() => useStrategyNav(ids));
    expect(result.current.selectedIndex).toBe(-1);
    expect(result.current.selectedId).toBeNull();
  });

  it("should select first item on j press", () => {
    const { result } = renderHook(() => useStrategyNav(ids));
    act(() => fireKey("j"));
    expect(result.current.selectedIndex).toBe(0);
    expect(result.current.selectedId).toBe("strat-1");
  });

  it("should advance selection on repeated j", () => {
    const { result } = renderHook(() => useStrategyNav(ids));
    act(() => fireKey("j"));
    act(() => fireKey("j"));
    expect(result.current.selectedIndex).toBe(1);
    expect(result.current.selectedId).toBe("strat-2");
  });

  it("should wrap to first on j past last", () => {
    const { result } = renderHook(() => useStrategyNav(ids));
    act(() => fireKey("j"));
    act(() => fireKey("j"));
    act(() => fireKey("j"));
    act(() => fireKey("j")); // wraps
    expect(result.current.selectedIndex).toBe(0);
  });

  it("should go to last on k from start", () => {
    const { result } = renderHook(() => useStrategyNav(ids));
    act(() => fireKey("j")); // index 0
    act(() => fireKey("k")); // wraps to last
    expect(result.current.selectedIndex).toBe(2);
  });

  it("should navigate on Enter", () => {
    const { result } = renderHook(() => useStrategyNav(ids));
    act(() => fireKey("j")); // select strat-1
    act(() => fireKey("Enter"));
    expect(mockNavigate).toHaveBeenCalledWith("/strategies/strat-1");
  });

  it("should deselect on Escape", () => {
    const { result } = renderHook(() => useStrategyNav(ids));
    act(() => fireKey("j"));
    expect(result.current.selectedIndex).toBe(0);
    act(() => fireKey("Escape"));
    expect(result.current.selectedIndex).toBe(-1);
  });
});
