/**
 * Tests for useDebounce hook.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useDebounce } from "./useDebounce";

describe("useDebounce", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("should return initial value immediately", () => {
    const { result } = renderHook(() => useDebounce("initial", 500));

    expect(result.current).toBe("initial");
  });

  it("should debounce value changes", () => {
    const { result, rerender } = renderHook(
      ({ value, delay }) => useDebounce(value, delay),
      { initialProps: { value: "first", delay: 500 } }
    );

    expect(result.current).toBe("first");

    // Change value
    rerender({ value: "second", delay: 500 });

    // Should still be "first" before timeout
    expect(result.current).toBe("first");

    // Fast-forward time
    act(() => {
      vi.advanceTimersByTime(500);
    });

    // Now should be "second"
    expect(result.current).toBe("second");
  });

  it("should reset timer on rapid changes", () => {
    const { result, rerender } = renderHook(
      ({ value, delay }) => useDebounce(value, delay),
      { initialProps: { value: "initial", delay: 500 } }
    );

    // Rapid changes
    rerender({ value: "change1", delay: 500 });
    act(() => vi.advanceTimersByTime(200));

    rerender({ value: "change2", delay: 500 });
    act(() => vi.advanceTimersByTime(200));

    rerender({ value: "change3", delay: 500 });
    act(() => vi.advanceTimersByTime(200));

    // Still initial because timer keeps resetting
    expect(result.current).toBe("initial");

    // Wait for final debounce
    act(() => vi.advanceTimersByTime(500));

    // Now should be final value
    expect(result.current).toBe("change3");
  });

  it("should work with different data types", () => {
    // Number
    const { result: numResult } = renderHook(() => useDebounce(42, 100));
    expect(numResult.current).toBe(42);

    // Object
    const obj = { key: "value" };
    const { result: objResult } = renderHook(() => useDebounce(obj, 100));
    expect(objResult.current).toEqual(obj);

    // Array
    const arr = [1, 2, 3];
    const { result: arrResult } = renderHook(() => useDebounce(arr, 100));
    expect(arrResult.current).toEqual(arr);

    // Boolean
    const { result: boolResult } = renderHook(() => useDebounce(true, 100));
    expect(boolResult.current).toBe(true);
  });

  it("should handle delay changes", () => {
    const { result, rerender } = renderHook(
      ({ value, delay }) => useDebounce(value, delay),
      { initialProps: { value: "test", delay: 500 } }
    );

    rerender({ value: "newValue", delay: 1000 });

    act(() => vi.advanceTimersByTime(500));

    // Should still be old value because delay increased
    expect(result.current).toBe("test");

    act(() => vi.advanceTimersByTime(500));

    // Now should be new value
    expect(result.current).toBe("newValue");
  });

  it("should handle zero delay", () => {
    const { result, rerender } = renderHook(
      ({ value, delay }) => useDebounce(value, delay),
      { initialProps: { value: "initial", delay: 0 } }
    );

    rerender({ value: "updated", delay: 0 });

    act(() => vi.advanceTimersByTime(0));

    expect(result.current).toBe("updated");
  });

  it("should cleanup timeout on unmount", () => {
    const clearTimeoutSpy = vi.spyOn(global, "clearTimeout");

    const { unmount, rerender } = renderHook(
      ({ value }) => useDebounce(value, 500),
      { initialProps: { value: "initial" } }
    );

    rerender({ value: "updated" });
    unmount();

    expect(clearTimeoutSpy).toHaveBeenCalled();
    clearTimeoutSpy.mockRestore();
  });
});
