import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { WebSocketManager } from "../ws";

// Mock stores
vi.mock("@/stores/connection.store", () => ({
  useConnectionStore: {
    getState: () => ({
      setStatus: vi.fn(),
      incrementReconnect: vi.fn(),
      resetReconnect: vi.fn(),
      updateLastPong: vi.fn(),
    }),
  },
}));

vi.mock("@/stores/auth.store", () => ({
  useAuthStore: {
    getState: () => ({ token: "test-jwt-token" }),
  },
}));

vi.mock("@/config", () => ({
  getWsUrl: () => "ws://localhost:8000/ws",
}));

// WebSocket mock
class MockWebSocket {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSING = 2;
  static CLOSED = 3;
  readyState = MockWebSocket.OPEN;
  url: string;
  onopen: ((ev: Event) => void) | null = null;
  onclose: ((ev: CloseEvent) => void) | null = null;
  onmessage: ((ev: MessageEvent) => void) | null = null;
  onerror: ((ev: Event) => void) | null = null;
  sentMessages: string[] = [];

  constructor(url: string) {
    this.url = url;
    // Simulate async open
    setTimeout(() => {
      if (this.onopen) this.onopen(new Event("open"));
    }, 0);
  }

  send(data: string) {
    this.sentMessages.push(data);
  }

  close() {
    this.readyState = MockWebSocket.CLOSED;
    if (this.onclose) this.onclose(new CloseEvent("close"));
  }

  // Test helper: simulate receiving a message
  simulateMessage(data: unknown) {
    if (this.onmessage) {
      this.onmessage(new MessageEvent("message", { data: JSON.stringify(data) }));
    }
  }
}

describe("WebSocketManager", () => {
  let manager: WebSocketManager;
  let mockWs: MockWebSocket;

  beforeEach(() => {
    vi.useFakeTimers();
    // Override global WebSocket
    vi.stubGlobal(
      "WebSocket",
      vi.fn().mockImplementation((url: string) => {
        mockWs = new MockWebSocket(url);
        return mockWs;
      }),
    );
    // Also stub the static constants on the global
    (globalThis.WebSocket as unknown as Record<string, number>).OPEN = 1;
    (globalThis.WebSocket as unknown as Record<string, number>).CLOSED = 3;
    (globalThis.WebSocket as unknown as Record<string, number>).CONNECTING = 0;

    manager = new WebSocketManager();
  });

  afterEach(() => {
    manager.disconnect();
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("connects to WebSocket URL", () => {
    manager.connect("ws://localhost:8000/ws", "jwt-token");
    expect(globalThis.WebSocket).toHaveBeenCalledWith("ws://localhost:8000/ws");
  });

  it("sends auth message on open", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt-token");
    await vi.advanceTimersByTimeAsync(10);
    const authMsg = mockWs.sentMessages.find((m) => {
      const parsed = JSON.parse(m);
      return parsed.type === "auth";
    });
    expect(authMsg).toBeDefined();
    expect(JSON.parse(authMsg!)).toEqual({ type: "auth", token: "jwt-token" });
  });

  it("subscribes to a channel", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);
    manager.subscribe("orders");
    const subMsg = mockWs.sentMessages.find((m) => {
      const parsed = JSON.parse(m);
      return parsed.type === "subscribe" && parsed.channel === "orders";
    });
    expect(subMsg).toBeDefined();
  });

  it("unsubscribes from a channel", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);
    manager.subscribe("orders");
    manager.unsubscribe("orders");
    const unsubMsg = mockWs.sentMessages.find((m) => {
      const parsed = JSON.parse(m);
      return parsed.type === "unsubscribe" && parsed.channel === "orders";
    });
    expect(unsubMsg).toBeDefined();
  });

  it("routes messages to correct channel listeners", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);

    const ordersCallback = vi.fn();
    const positionsCallback = vi.fn();
    manager.on("orders", ordersCallback);
    manager.on("positions", positionsCallback);

    mockWs.simulateMessage({ channel: "orders", data: { id: "o1" } });
    expect(ordersCallback).toHaveBeenCalledWith({ id: "o1" });
    expect(positionsCallback).not.toHaveBeenCalled();
  });

  it("returns unsubscribe function from on()", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);

    const callback = vi.fn();
    const unsub = manager.on("orders", callback);

    mockWs.simulateMessage({ channel: "orders", data: { id: "o1" } });
    expect(callback).toHaveBeenCalledTimes(1);

    unsub();
    mockWs.simulateMessage({ channel: "orders", data: { id: "o2" } });
    expect(callback).toHaveBeenCalledTimes(1); // not called again
  });

  it("removes listener via off()", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);

    const callback = vi.fn();
    manager.on("orders", callback);

    mockWs.simulateMessage({ channel: "orders", data: { id: "o1" } });
    expect(callback).toHaveBeenCalledTimes(1);

    manager.off("orders", callback);
    mockWs.simulateMessage({ channel: "orders", data: { id: "o2" } });
    expect(callback).toHaveBeenCalledTimes(1);
  });

  it("reconnects with exponential backoff on close", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10); // onopen fires

    // Simulate server closing connection
    mockWs.close(); // triggers onclose -> scheduleReconnect at 1000ms

    // Before the 1s delay, no reconnect yet
    expect(globalThis.WebSocket).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(500);
    expect(globalThis.WebSocket).toHaveBeenCalledTimes(1); // still waiting

    // After 1s total, reconnect fires
    await vi.advanceTimersByTimeAsync(500);
    expect(globalThis.WebSocket).toHaveBeenCalledTimes(2);

    // Allow onopen to fire on new connection (resets reconnectDelay to MIN)
    await vi.advanceTimersByTimeAsync(10);

    // Close again — delay was reset to MIN_DELAY=1000 by onopen,
    // scheduleReconnect uses 1000ms then bumps to 2000ms for next time
    mockWs.close();

    // Reconnect fires after another 1000ms
    await vi.advanceTimersByTimeAsync(999);
    expect(globalThis.WebSocket).toHaveBeenCalledTimes(2); // not yet
    await vi.advanceTimersByTimeAsync(10);
    expect(globalThis.WebSocket).toHaveBeenCalledTimes(3); // fired
  });

  it("re-subscribes to channels on reconnect", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);
    manager.subscribe("orders");
    manager.subscribe("positions");

    // Reconnect
    mockWs.close();
    await vi.advanceTimersByTimeAsync(1000);
    await vi.advanceTimersByTimeAsync(10);

    // Check re-subscription messages on the new connection
    const subMessages = mockWs.sentMessages
      .map((m) => JSON.parse(m))
      .filter((m: { type: string }) => m.type === "subscribe");
    const channels = subMessages.map((m: { channel: string }) => m.channel);
    expect(channels).toContain("orders");
    expect(channels).toContain("positions");
  });

  it("does not reconnect after disconnect()", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);
    manager.disconnect();
    await vi.advanceTimersByTimeAsync(5000);
    // Only the initial connect
    expect(globalThis.WebSocket).toHaveBeenCalledTimes(1);
  });

  it("sends data via send()", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);
    manager.send({ type: "ping" });
    const pingMsg = mockWs.sentMessages.find((m) => {
      const parsed = JSON.parse(m);
      return parsed.type === "ping";
    });
    expect(pingMsg).toBeDefined();
  });

  it("broadcasts to wildcard listeners", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);

    const wildcardCb = vi.fn();
    manager.on("*", wildcardCb);

    mockWs.simulateMessage({ channel: "orders", data: { id: "o1" } });
    expect(wildcardCb).toHaveBeenCalledWith({
      channel: "orders",
      data: { id: "o1" },
    });
  });

  it("handles pong messages without routing to channel listeners", async () => {
    manager.connect("ws://localhost:8000/ws", "jwt");
    await vi.advanceTimersByTimeAsync(10);

    // Register a listener that should NOT be called for pong messages
    const channelCb = vi.fn();
    manager.on("pong", channelCb);

    mockWs.simulateMessage({ type: "pong", timestamp: 123456 });

    // Pong is handled internally (updateLastPong), not routed to channel listeners
    // The pong message has type="pong" but no channel field, so channel listeners
    // for "pong" should not be called
    expect(channelCb).not.toHaveBeenCalled();
  });
});
