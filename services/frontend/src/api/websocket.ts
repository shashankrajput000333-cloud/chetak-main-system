import { useConnectionStore } from "@/stores/connectionStore";
import { useMarketStore } from "@/stores/marketStore";
import { useTradingStore } from "@/stores/tradingStore";
import { getWsUrl } from "@/config";
import type { Order, Position } from "@/lib/types";

// WebSocket message types
export interface TickData {
  symbol: string;
  ltp: number;
  volume: number;
  bid: number;
  ask: number;
  timestamp: string;
}

export interface CandleData {
  symbol: string;
  timestamp: string;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface WSAuthMessage {
  type: "auth";
  token: string;
}

export interface WSSubscribeMessage {
  type: "subscribe";
  channel: "ticks" | "orders" | "positions" | "strategy_status";
  symbols?: string[];
}

export interface WSUnsubscribeMessage {
  type: "unsubscribe";
  channel: "ticks" | "orders" | "positions" | "strategy_status";
  symbols?: string[];
}

export interface WSPingMessage {
  type: "ping";
  timestamp: number;
}

export interface WSPongMessage {
  type: "pong";
  timestamp: number;
}

export interface WSTickMessage {
  type: "tick";
  data: TickData;
}

export interface WSCandleMessage {
  type: "candle";
  data: CandleData;
}

export interface WSOrderMessage {
  type: "order";
  data: Order;
}

export interface WSPositionMessage {
  type: "position";
  data: Position;
}

export interface WSStrategyStatusMessage {
  type: "strategy_status";
  data: {
    strategy_id: string;
    status: string;
    message?: string;
  };
}

export type WSOutgoingMessage = WSAuthMessage | WSSubscribeMessage | WSUnsubscribeMessage | WSPingMessage;
export type WSIncomingMessage = WSPongMessage | WSTickMessage | WSCandleMessage | WSOrderMessage | WSPositionMessage | WSStrategyStatusMessage;

class WebSocketClient {
  private static instance: WebSocketClient;
  private ws: WebSocket | null = null;
  private token: string | null = null;
  private reconnectAttempts = 0;
  private maxReconnectDelay = 30000; // 30 seconds
  private reconnectTimeout: ReturnType<typeof setTimeout> | null = null;
  private pingInterval: ReturnType<typeof setInterval> | null = null;
  private pongTimeout: ReturnType<typeof setTimeout> | null = null;
  private isConnecting = false;
  private shouldReconnect = true;

  // rAF tick batching — accumulate ticks, flush once per frame (max 4/sec)
  private tickBuffer: Map<string, { symbol: string; ltp: number; volume: number; timestamp: number }> = new Map();
  private tickRafId: ReturnType<typeof requestAnimationFrame> | null = null;
  private lastTickFlush = 0;
  private static readonly TICK_FLUSH_INTERVAL = 250; // 4 FPS max for tick updates

  private constructor() {}

  public static getInstance(): WebSocketClient {
    if (!WebSocketClient.instance) {
      WebSocketClient.instance = new WebSocketClient();
    }
    return WebSocketClient.instance;
  }

  public connect(token: string): void {
    if (this.isConnecting || (this.ws && this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    this.token = token;
    this.shouldReconnect = true;
    this.isConnecting = true;

    try {
      const wsUrl = getWsUrl();
      
      this.ws = new WebSocket(wsUrl);

      this.ws.onopen = () => {
        this.isConnecting = false;
        this.reconnectAttempts = 0;
        useConnectionStore.getState().setStatus("connected");
        useConnectionStore.getState().resetReconnect();

        // Send authentication message
        if (this.token) {
          this.send({ type: "auth", token: this.token });
        }

        // Start heartbeat
        this.startHeartbeat();
      };

      this.ws.onmessage = (event) => {
        this.handleMessage(event.data);
      };

      this.ws.onerror = (error) => {
        console.error("WebSocket error:", error);
        this.isConnecting = false;
      };

      this.ws.onclose = () => {
        this.isConnecting = false;
        this.stopHeartbeat();
        useConnectionStore.getState().setStatus("disconnected");

        if (this.shouldReconnect) {
          this.scheduleReconnect();
        }
      };
    } catch (error) {
      console.error("Failed to create WebSocket:", error);
      this.isConnecting = false;
      if (this.shouldReconnect) {
        this.scheduleReconnect();
      }
    }
  }

  public disconnect(): void {
    this.shouldReconnect = false;
    this.stopHeartbeat();
    
    if (this.reconnectTimeout) {
      clearTimeout(this.reconnectTimeout);
      this.reconnectTimeout = null;
    }

    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }

    useConnectionStore.getState().setStatus("disconnected");
  }

  public subscribe(channel: "ticks" | "orders" | "positions" | "strategy_status", symbols?: string[]): void {
    this.send({ type: "subscribe", channel, symbols });
  }

  public unsubscribe(channel: "ticks" | "orders" | "positions" | "strategy_status", symbols?: string[]): void {
    this.send({ type: "unsubscribe", channel, symbols });
  }

  private send(message: WSOutgoingMessage): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(message));
    }
  }

  private handleMessage(data: string): void {
    try {
      const message = JSON.parse(data) as WSIncomingMessage;

      switch (message.type) {
        case "pong":
          this.handlePong();
          break;

        case "tick": {
          // Batch ticks via rAF — prevents re-render storms at 100+ ticks/sec
          const storeTick = {
            symbol: message.data.symbol,
            ltp: message.data.ltp,
            volume: message.data.volume,
            timestamp: new Date(message.data.timestamp).getTime(),
          };
          this.enqueueTick(storeTick);
          break;
        }

        case "candle": {
          // Convert websocket candle data to store format
          const storeCandle = {
            time: Math.floor(new Date(message.data.timestamp).getTime() / 1000), // Convert to Unix seconds
            open: message.data.open,
            high: message.data.high,
            low: message.data.low,
            close: message.data.close,
            volume: message.data.volume,
          };
          useMarketStore.getState().updateCandle(message.data.symbol, storeCandle);
          break;
        }

        case "order":
          this.handleOrderUpdate(message.data);
          break;

        case "position":
          this.handlePositionUpdate(message.data);
          break;

        case "strategy_status":
          useTradingStore.getState().addActivity({
            type: "signal",
            message: `Strategy ${message.data.status}: ${message.data.strategy_id}${message.data.message ? ` — ${message.data.message}` : ""}`,
          });
          break;

        default:
          if (import.meta.env.DEV) console.warn("Unknown message type:", message);
      }
    } catch (error) {
      console.error("Failed to parse WebSocket message:", error);
    }
  }

  private handleOrderUpdate(order: Order): void {
    const store = useTradingStore.getState();
    const currentOrders = store.orders;
    const index = currentOrders.findIndex((o) => o.id === order.id || o.order_id === order.order_id);

    if (index >= 0) {
      const updatedOrders = [...currentOrders];
      updatedOrders[index] = order;
      store.setOrders(updatedOrders);
    } else {
      store.setOrders([...currentOrders, order]);
    }

    // Populate activity feed from WebSocket order events
    const status = (order.status ?? "").toLowerCase();
    const symbol = order.symbol ?? "";
    if (status.includes("fill")) {
      store.addActivity({ type: "order_filled", message: `Order filled: ${order.side} ${order.quantity} ${symbol}`, symbol });
    } else if (status.includes("cancel")) {
      store.addActivity({ type: "order_cancelled", message: `Order cancelled: ${symbol}`, symbol });
    } else if (status.includes("reject")) {
      store.addActivity({ type: "order_rejected", message: `Order rejected: ${symbol}`, symbol });
    } else {
      store.addActivity({ type: "order_placed", message: `Order placed: ${order.side} ${order.quantity} ${symbol}`, symbol });
    }
  }

  private handlePositionUpdate(position: Position): void {
    const store = useTradingStore.getState();
    const currentPositions = store.positions;
    const index = currentPositions.findIndex((p) => p.symbol === position.symbol);

    if (index >= 0) {
      const updatedPositions = [...currentPositions];
      updatedPositions[index] = position;
      store.setPositions(updatedPositions);
    } else {
      store.setPositions([...currentPositions, position]);
    }

    // Populate activity feed from position updates
    store.addActivity({
      type: "order_filled",
      message: `Position updated: ${position.side} ${position.quantity} ${position.symbol}`,
      symbol: position.symbol,
    });
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();

    // Send ping every 30 seconds
    this.pingInterval = setInterval(() => {
      this.send({ type: "ping", timestamp: Date.now() });

      // Expect pong within 10 seconds
      this.pongTimeout = setTimeout(() => {
        if (import.meta.env.DEV) console.warn("Pong timeout - reconnecting");
        this.ws?.close();
      }, 10000);
    }, 30000);
  }

  private stopHeartbeat(): void {
    if (this.pingInterval) {
      clearInterval(this.pingInterval);
      this.pingInterval = null;
    }
    if (this.pongTimeout) {
      clearTimeout(this.pongTimeout);
      this.pongTimeout = null;
    }
  }

  private handlePong(): void {
    if (this.pongTimeout) {
      clearTimeout(this.pongTimeout);
      this.pongTimeout = null;
    }
    useConnectionStore.getState().updateLastPong(Date.now());
  }

  private scheduleReconnect(): void {
    if (this.reconnectTimeout) {
      clearTimeout(this.reconnectTimeout);
    }

    useConnectionStore.getState().setStatus("reconnecting");
    useConnectionStore.getState().incrementReconnect();
    this.reconnectAttempts++;

    // Exponential backoff: 1s, 2s, 4s, 8s, 16s, 30s (max)
    const baseDelay = Math.min(1000 * Math.pow(2, this.reconnectAttempts - 1), this.maxReconnectDelay);
    
    // Add random jitter 0-500ms
    const jitter = Math.random() * 500;
    const delay = baseDelay + jitter;

    if (import.meta.env.DEV) console.log(`Reconnecting in ${Math.round(delay / 1000)}s (attempt ${this.reconnectAttempts})`);

    this.reconnectTimeout = setTimeout(() => {
      if (this.token && this.shouldReconnect) {
        this.connect(this.token);
      }
    }, delay);
  }

  private enqueueTick(tick: { symbol: string; ltp: number; volume: number; timestamp: number }): void {
    this.tickBuffer.set(tick.symbol, tick);

    const now = performance.now();
    const elapsed = now - this.lastTickFlush;

    if (elapsed >= WebSocketClient.TICK_FLUSH_INTERVAL) {
      // Enough time passed — flush on next frame
      if (this.tickRafId) cancelAnimationFrame(this.tickRafId);
      this.tickRafId = requestAnimationFrame(() => this.flushTicks());
    } else if (!this.tickRafId) {
      // Schedule flush for next frame
      this.tickRafId = requestAnimationFrame(() => this.flushTicks());
    }
  }

  private flushTicks(): void {
    this.tickRafId = null;
    if (this.tickBuffer.size === 0) return;

    const ticks = Array.from(this.tickBuffer.values());
    this.tickBuffer.clear();
    this.lastTickFlush = performance.now();

    useMarketStore.getState().batchUpdateTicks(ticks);
  }

  public isConnected(): boolean {
    return this.ws !== null && this.ws.readyState === WebSocket.OPEN;
  }
}

export const wsClient = WebSocketClient.getInstance();
