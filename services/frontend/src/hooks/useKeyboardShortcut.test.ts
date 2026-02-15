/**
 * Tests for useKeyboardShortcut hook.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useKeyboardShortcut } from "./useKeyboardShortcut";

describe("useKeyboardShortcut", () => {
  let addEventListenerSpy: ReturnType<typeof vi.spyOn>;
  let removeEventListenerSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    addEventListenerSpy = vi.spyOn(document, "addEventListener");
    removeEventListenerSpy = vi.spyOn(document, "removeEventListener");
  });

  afterEach(() => {
    addEventListenerSpy.mockRestore();
    removeEventListenerSpy.mockRestore();
  });

  it("should add keydown listener on mount", () => {
    const callback = vi.fn();
    renderHook(() => useKeyboardShortcut("k", callback));

    expect(addEventListenerSpy).toHaveBeenCalledWith(
      "keydown",
      expect.any(Function)
    );
  });

  it("should remove listener on unmount", () => {
    const callback = vi.fn();
    const { unmount } = renderHook(() => useKeyboardShortcut("k", callback));

    unmount();

    expect(removeEventListenerSpy).toHaveBeenCalledWith(
      "keydown",
      expect.any(Function)
    );
  });

  it("should call callback when key is pressed", () => {
    const callback = vi.fn();
    renderHook(() => useKeyboardShortcut("k", callback));

    act(() => {
      const event = new KeyboardEvent("keydown", { key: "k" });
      document.dispatchEvent(event);
    });

    expect(callback).toHaveBeenCalled();
  });

  it("should not call callback for different key", () => {
    const callback = vi.fn();
    renderHook(() => useKeyboardShortcut("k", callback));

    act(() => {
      const event = new KeyboardEvent("keydown", { key: "j" });
      document.dispatchEvent(event);
    });

    expect(callback).not.toHaveBeenCalled();
  });

  it("should handle modifier keys - ctrl", () => {
    const callback = vi.fn();
    renderHook(() =>
      useKeyboardShortcut("k", callback, { ctrl: true })
    );

    // Without ctrl - should not trigger
    act(() => {
      const event = new KeyboardEvent("keydown", { key: "k" });
      document.dispatchEvent(event);
    });
    expect(callback).not.toHaveBeenCalled();

    // With ctrl - should trigger
    act(() => {
      const event = new KeyboardEvent("keydown", { key: "k", ctrlKey: true });
      document.dispatchEvent(event);
    });
    expect(callback).toHaveBeenCalled();
  });

  it("should handle modifier keys - meta", () => {
    const callback = vi.fn();
    renderHook(() =>
      useKeyboardShortcut("k", callback, { meta: true })
    );

    act(() => {
      const event = new KeyboardEvent("keydown", { key: "k", metaKey: true });
      document.dispatchEvent(event);
    });

    expect(callback).toHaveBeenCalled();
  });

  it("should handle modifier keys - shift", () => {
    const callback = vi.fn();
    renderHook(() =>
      useKeyboardShortcut("K", callback, { shift: true })
    );

    act(() => {
      const event = new KeyboardEvent("keydown", { key: "K", shiftKey: true });
      document.dispatchEvent(event);
    });

    expect(callback).toHaveBeenCalled();
  });

  it("should handle modifier keys - alt", () => {
    const callback = vi.fn();
    renderHook(() =>
      useKeyboardShortcut("k", callback, { alt: true })
    );

    act(() => {
      const event = new KeyboardEvent("keydown", { key: "k", altKey: true });
      document.dispatchEvent(event);
    });

    expect(callback).toHaveBeenCalled();
  });

  it("should handle combined modifiers", () => {
    const callback = vi.fn();
    renderHook(() =>
      useKeyboardShortcut("k", callback, { ctrl: true, shift: true })
    );

    // Only ctrl - should not trigger
    act(() => {
      const event = new KeyboardEvent("keydown", { key: "k", ctrlKey: true });
      document.dispatchEvent(event);
    });
    expect(callback).not.toHaveBeenCalled();

    // Ctrl + Shift - should trigger
    act(() => {
      const event = new KeyboardEvent("keydown", {
        key: "K",
        ctrlKey: true,
        shiftKey: true,
      });
      document.dispatchEvent(event);
    });
    expect(callback).toHaveBeenCalled();
  });

  it("should update callback when changed", () => {
    const callback1 = vi.fn();
    const callback2 = vi.fn();

    const { rerender } = renderHook(
      ({ callback }) => useKeyboardShortcut("k", callback),
      { initialProps: { callback: callback1 } }
    );

    rerender({ callback: callback2 });

    act(() => {
      const event = new KeyboardEvent("keydown", { key: "k" });
      document.dispatchEvent(event);
    });

    expect(callback1).not.toHaveBeenCalled();
    expect(callback2).toHaveBeenCalled();
  });
});
