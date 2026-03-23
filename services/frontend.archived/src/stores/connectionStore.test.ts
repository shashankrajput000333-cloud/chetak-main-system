/**
 * Tests for connectionStore.
 */
import { describe, it, expect, beforeEach } from "vitest";
import { useConnectionStore } from "./connectionStore";

describe("connectionStore", () => {
  beforeEach(() => {
    // Reset store state before each test
    useConnectionStore.setState({
      status: "disconnected",
      reconnectAttempts: 0,
      lastPong: null,
    });
  });

  describe("initial state", () => {
    it("should have disconnected status", () => {
      const state = useConnectionStore.getState();
      expect(state.status).toBe("disconnected");
    });

    it("should have zero reconnect attempts", () => {
      const state = useConnectionStore.getState();
      expect(state.reconnectAttempts).toBe(0);
    });

    it("should have null lastPong", () => {
      const state = useConnectionStore.getState();
      expect(state.lastPong).toBeNull();
    });
  });

  describe("setStatus", () => {
    it("should set status to connected", () => {
      const { setStatus } = useConnectionStore.getState();

      setStatus("connected");

      const state = useConnectionStore.getState();
      expect(state.status).toBe("connected");
    });

    it("should set status to reconnecting", () => {
      const { setStatus } = useConnectionStore.getState();

      setStatus("reconnecting");

      const state = useConnectionStore.getState();
      expect(state.status).toBe("reconnecting");
    });

    it("should set status to disconnected", () => {
      const { setStatus } = useConnectionStore.getState();

      setStatus("connected");
      setStatus("disconnected");

      const state = useConnectionStore.getState();
      expect(state.status).toBe("disconnected");
    });
  });

  describe("updateLastPong", () => {
    it("should update lastPong timestamp", () => {
      const { updateLastPong } = useConnectionStore.getState();
      const timestamp = Date.now();

      updateLastPong(timestamp);

      const state = useConnectionStore.getState();
      expect(state.lastPong).toBe(timestamp);
    });

    it("should update lastPong multiple times", () => {
      const { updateLastPong } = useConnectionStore.getState();

      updateLastPong(1000);
      expect(useConnectionStore.getState().lastPong).toBe(1000);

      updateLastPong(2000);
      expect(useConnectionStore.getState().lastPong).toBe(2000);

      updateLastPong(3000);
      expect(useConnectionStore.getState().lastPong).toBe(3000);
    });
  });

  describe("incrementReconnect", () => {
    it("should increment reconnect attempts", () => {
      const { incrementReconnect } = useConnectionStore.getState();

      incrementReconnect();

      const state = useConnectionStore.getState();
      expect(state.reconnectAttempts).toBe(1);
    });

    it("should increment multiple times", () => {
      const { incrementReconnect } = useConnectionStore.getState();

      incrementReconnect();
      incrementReconnect();
      incrementReconnect();

      const state = useConnectionStore.getState();
      expect(state.reconnectAttempts).toBe(3);
    });
  });

  describe("resetReconnect", () => {
    it("should reset reconnect attempts to zero", () => {
      const { incrementReconnect, resetReconnect } = useConnectionStore.getState();

      incrementReconnect();
      incrementReconnect();
      incrementReconnect();
      resetReconnect();

      const state = useConnectionStore.getState();
      expect(state.reconnectAttempts).toBe(0);
    });

    it("should be safe to call when already zero", () => {
      const { resetReconnect } = useConnectionStore.getState();

      expect(() => resetReconnect()).not.toThrow();
      expect(useConnectionStore.getState().reconnectAttempts).toBe(0);
    });
  });

  describe("integration scenarios", () => {
    it("should handle connection established flow", () => {
      const { setStatus, updateLastPong, resetReconnect } =
        useConnectionStore.getState();

      // Connection established
      setStatus("connected");
      updateLastPong(Date.now());
      resetReconnect();

      const state = useConnectionStore.getState();
      expect(state.status).toBe("connected");
      expect(state.lastPong).not.toBeNull();
      expect(state.reconnectAttempts).toBe(0);
    });

    it("should handle reconnection flow", () => {
      const { setStatus, incrementReconnect, updateLastPong, resetReconnect } =
        useConnectionStore.getState();

      // Initial connection
      setStatus("connected");
      updateLastPong(Date.now());

      // Connection lost
      setStatus("reconnecting");
      incrementReconnect();

      expect(useConnectionStore.getState().status).toBe("reconnecting");
      expect(useConnectionStore.getState().reconnectAttempts).toBe(1);

      // Reconnection attempt 2
      incrementReconnect();
      expect(useConnectionStore.getState().reconnectAttempts).toBe(2);

      // Reconnection successful
      setStatus("connected");
      updateLastPong(Date.now());
      resetReconnect();

      const state = useConnectionStore.getState();
      expect(state.status).toBe("connected");
      expect(state.reconnectAttempts).toBe(0);
    });

    it("should handle permanent disconnection", () => {
      const { setStatus, incrementReconnect } = useConnectionStore.getState();

      setStatus("connected");
      setStatus("reconnecting");

      // Multiple failed reconnection attempts
      for (let i = 0; i < 5; i++) {
        incrementReconnect();
      }

      // Give up
      setStatus("disconnected");

      const state = useConnectionStore.getState();
      expect(state.status).toBe("disconnected");
      expect(state.reconnectAttempts).toBe(5);
    });
  });
});
