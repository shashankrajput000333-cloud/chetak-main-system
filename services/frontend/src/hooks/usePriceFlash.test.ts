import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { usePriceFlash } from "./usePriceFlash";

describe("usePriceFlash", () => {
  beforeEach(() => { vi.useFakeTimers(); });
  afterEach(() => { vi.useRealTimers(); });

  it("should return empty map on first render", () => {
    const { result } = renderHook(() =>
      usePriceFlash([{ key: "RELIANCE", value: 2500 }]),
    );
    expect(result.current.size).toBe(0);
  });

  it("should detect upward price change", () => {
    const { result, rerender } = renderHook(
      ({ items }) => usePriceFlash(items),
      { initialProps: { items: [{ key: "RELIANCE", value: 2500 }] } },
    );
    rerender({ items: [{ key: "RELIANCE", value: 2510 }] });
    expect(result.current.get("RELIANCE")).toBe("up");
  });

  it("should detect downward price change", () => {
    const { result, rerender } = renderHook(
      ({ items }) => usePriceFlash(items),
      { initialProps: { items: [{ key: "RELIANCE", value: 2500 }] } },
    );
    rerender({ items: [{ key: "RELIANCE", value: 2490 }] });
    expect(result.current.get("RELIANCE")).toBe("down");
  });

  it("should clear flashes after 600ms", () => {
    const { result, rerender } = renderHook(
      ({ items }) => usePriceFlash(items),
      { initialProps: { items: [{ key: "TCS", value: 3000 }] } },
    );
    rerender({ items: [{ key: "TCS", value: 3010 }] });
    expect(result.current.size).toBe(1);
    act(() => { vi.advanceTimersByTime(700); });
    expect(result.current.size).toBe(0);
  });

  it("should track multiple symbols independently", () => {
    const { result, rerender } = renderHook(
      ({ items }) => usePriceFlash(items),
      {
        initialProps: {
          items: [
            { key: "RELIANCE", value: 2500 },
            { key: "TCS", value: 3000 },
          ],
        },
      },
    );
    rerender({
      items: [
        { key: "RELIANCE", value: 2510 },
        { key: "TCS", value: 2990 },
      ],
    });
    expect(result.current.get("RELIANCE")).toBe("up");
    expect(result.current.get("TCS")).toBe("down");
  });

  it("should not flash when value is unchanged", () => {
    const { result, rerender } = renderHook(
      ({ items }) => usePriceFlash(items),
      { initialProps: { items: [{ key: "INFY", value: 1500 }] } },
    );
    rerender({ items: [{ key: "INFY", value: 1500 }] });
    expect(result.current.size).toBe(0);
  });
});
