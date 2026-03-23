import { useConnectionStore } from "@/stores/connection.store";
import { useAuthStore } from "@/stores/auth.store";
import { getWsUrl } from "@/config";

type MessageCallback = (data: unknown) => void;

/**
 * WebSocketManager — Singleton managing WS lifecycle, reconnect, channel routing.
 *
 * Protocol:
 *   1. Connect to WS_BASE_URL/ws
 *   2. First message: { type: "auth", token: "<JWT>" }
 *   3. Subscribe: { type: "subscribe", channel: "<name>" }
 *   4. Unsubscribe: { type: "unsubscribe", channel: "<name>" }
 *   5. Server pushes: { channel: "<name>", data: {...} }
 */
export class WebSocketManager {
  private ws: WebSocket | null = null;
  private listeners = new Map<string, Set<MessageCallback>>();
  private subscriptions = new Set<string>();
  private reconnectDelay = 1000;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private shouldReconnect = false;
  private url = "";
  private token = "";

  private static readonly MIN_DELAY = 1000;
  private static readonly MAX_DELAY = 30000;
  private static readonly BACKOFF_FACTOR = 2;

  /**
   * Open WebSocket connection and authenticate.
   */
  connect(url?: string, token?: string): void {
    this.url = url ?? getWsUrl();
    this.token = token ?? useAuthStore.getState().token;
    this.shouldReconnect = true;
    this.reconnectDelay = WebSocketManager.MIN_DELAY;
    this.openConnection();
  }

  /**
   * Gracefully close and stop reconnecting.
   */
  disconnect(): void {
    this.shouldReconnect = false;
    this.clearReconnectTimer();
    if (this.ws) {
      this.ws.onclose = null; // prevent reconnect handler
      this.ws.close();
      this.ws = null;
    }
    useConnectionStore.getState().setStatus("disconnected");
    useConnectionStore.getState().resetReconnect();
  }

  /**
   * Subscribe to a channel. Re-subscribes on reconnect automatically.
   */
  subscribe(channel: string): void {
    this.subscriptions.add(channel);
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "subscribe", channel }));
    }
  }

  /**
   * Unsubscribe from a channel.
   */
  unsubscribe(channel: string): void {
    this.subscriptions.delete(channel);
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "unsubscribe", channel }));
    }
  }

  /**
   * Register a listener for a channel. Returns an unsubscribe function.
   */
  on(channel: string, callback: MessageCallback): () => void {
    if (!this.listeners.has(channel)) {
      this.listeners.set(channel, new Set());
    }
    this.listeners.get(channel)!.add(callback);
    return () => {
      this.listeners.get(channel)?.delete(callback);
      if (this.listeners.get(channel)?.size === 0) {
        this.listeners.delete(channel);
      }
    };
  }

  /**
   * Remove a specific listener for a channel.
   */
  off(channel: string, callback: MessageCallback): void {
    this.listeners.get(channel)?.delete(callback);
    if (this.listeners.get(channel)?.size === 0) {
      this.listeners.delete(channel);
    }
  }

  /**
   * Send arbitrary data through the WebSocket.
   */
  send(data: unknown): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(data));
    }
  }

  /**
   * Get current WebSocket ready state.
   */
  get readyState(): number {
    return this.ws?.readyState ?? WebSocket.CLOSED;
  }

  // -- Internal --

  private openConnection(): void {
    try {
      this.ws = new WebSocket(this.url);
    } catch {
      this.scheduleReconnect();
      return;
    }

    this.ws.onopen = () => {
      useConnectionStore.getState().setStatus("connected");
      useConnectionStore.getState().resetReconnect();
      this.reconnectDelay = WebSocketManager.MIN_DELAY;

      // Authenticate
      if (this.token) {
        this.ws!.send(JSON.stringify({ type: "auth", token: this.token }));
      }

      // Re-subscribe to all channels
      for (const channel of this.subscriptions) {
        this.ws!.send(JSON.stringify({ type: "subscribe", channel }));
      }
    };

    this.ws.onmessage = (event: MessageEvent) => {
      try {
        const msg = JSON.parse(String(event.data)) as {
          channel?: string;
          type?: string;
          data?: unknown;
          timestamp?: number;
        };

        // Handle pong / heartbeat
        if (msg.type === "pong" || msg.type === "heartbeat") {
          useConnectionStore
            .getState()
            .updateLastPong(msg.timestamp ?? Date.now());
          return;
        }

        // Route to channel listeners
        const channel = msg.channel;
        if (channel && this.listeners.has(channel)) {
          for (const cb of this.listeners.get(channel)!) {
            try {
              cb(msg.data);
            } catch {
              // Listener error should not crash the manager
            }
          }
        }

        // Also broadcast to wildcard "*" listeners
        if (this.listeners.has("*")) {
          for (const cb of this.listeners.get("*")!) {
            try {
              cb(msg);
            } catch {
              // Listener error should not crash the manager
            }
          }
        }
      } catch {
        // Non-JSON message, ignore
      }
    };

    this.ws.onclose = () => {
      this.ws = null;
      if (this.shouldReconnect) {
        useConnectionStore.getState().setStatus("reconnecting");
        this.scheduleReconnect();
      } else {
        useConnectionStore.getState().setStatus("disconnected");
      }
    };

    this.ws.onerror = () => {
      // onclose will fire after onerror, triggering reconnect
    };
  }

  private scheduleReconnect(): void {
    this.clearReconnectTimer();
    useConnectionStore.getState().incrementReconnect();
    this.reconnectTimer = setTimeout(() => {
      this.openConnection();
    }, this.reconnectDelay);
    this.reconnectDelay = Math.min(
      this.reconnectDelay * WebSocketManager.BACKOFF_FACTOR,
      WebSocketManager.MAX_DELAY,
    );
  }

  private clearReconnectTimer(): void {
    if (this.reconnectTimer !== null) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
  }
}

/** Singleton WebSocket manager instance */
export const wsManager = new WebSocketManager();
