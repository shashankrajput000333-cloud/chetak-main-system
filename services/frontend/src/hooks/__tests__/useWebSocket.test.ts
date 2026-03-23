import { describe, it, expect, vi, beforeEach } from "vitest";
import { renderHook, act } from "@testing-library/react";
import { useWebSocket } from "../useWebSocket";

// Mock the wsManager
const mockSubscribe = vi.fn();
const mockUnsubscribe = vi.fn();
const mockOn = vi.fn().mockReturnValue(vi.fn()); // returns unsub fn

vi.mock("@/api/ws", () => ({
  wsManager: {
    subscribe: (...args: unknown[]) => mockSubscribe(...args),
    unsubscribe: (...args: unknown[]) => mockUnsubscribe(...args),
    on: (...args: unknown[]) => mockOn(...args),
  },
}));

vi.mock("@/stores/connection.store", () => ({
  useConnectionStore: vi.fn((selector: (s: Record<string, unknown>) => unknown) =>
    selector({ status: "connected", reconnectAttempts: 0, lastPong: 0 }),
  ),
}));

describe("useWebSocket", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("subscribes to channel on mount", () => {
    renderHook(() => useWebSocket("orders"));
    expect(mockSubscribe).toHaveBeenCalledWith("orders");
    expect(mockOn).toHaveBeenCalledWith("orders", expect.any(Function));
  });

  it("unsubscribes from channel on unmount", () => {
    const { unmount } = renderHook(() => useWebSocket("orders"));
    unmount();
    expect(mockUnsubscribe).toHaveBeenCalledWith("orders");
  });

  it("returns isConnected based on connection store status", () => {
    const { result } = renderHook(() => useWebSocket("orders"));
    expect(result.current.isConnected).toBe(true);
  });

  it("returns null data initially", () => {
    const { result } = renderHook(() => useWebSocket("orders"));
    expect(result.current.data).toBeNull();
  });

  it("updates data when message received", () => {
    let capturedCallback: ((data: unknown) => void) | null = null;
    mockOn.mockImplementation((_channel: string, cb: (data: unknown) => void) => {
      capturedCallback = cb;
      return vi.fn();
    });

    const { result } = renderHook(() => useWebSocket("orders"));

    act(() => {
      capturedCallback?.({ id: "order-1", status: "filled" });
    });

    expect(result.current.data).toEqual({ id: "order-1", status: "filled" });
  });

  it("does not subscribe when channel is null", () => {
    renderHook(() => useWebSocket(null));
    expect(mockSubscribe).not.toHaveBeenCalled();
    expect(mockOn).not.toHaveBeenCalled();
  });

  it("re-subscribes when channel changes", () => {
    const { rerender } = renderHook(
      ({ channel }: { channel: string }) => useWebSocket(channel),
      { initialProps: { channel: "orders" } },
    );

    expect(mockSubscribe).toHaveBeenCalledWith("orders");

    rerender({ channel: "positions" });

    // Old channel unsubscribed, new channel subscribed
    expect(mockUnsubscribe).toHaveBeenCalledWith("orders");
    expect(mockSubscribe).toHaveBeenCalledWith("positions");
  });

  it("exposes subscribe and unsubscribe functions", () => {
    const { result } = renderHook(() => useWebSocket("orders"));
    expect(typeof result.current.subscribe).toBe("function");
    expect(typeof result.current.unsubscribe).toBe("function");

    result.current.subscribe("ticks:NSE:RELIANCE");
    expect(mockSubscribe).toHaveBeenCalledWith("ticks:NSE:RELIANCE");
  });
});
