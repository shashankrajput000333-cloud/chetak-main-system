import { useConnectionStore } from "@/stores/connection.store";
import { useMarketStore } from "@/stores/market.store";
import { useTradingStore } from "@/stores/trading.store";
import { getWsUrl } from "@/config";
import type { WSOutgoingMessage } from "@/types/websocket";
import type { Order, Position, Signal, Fill } from "@/types/trading";
import type { KillSwitchState } from "@/types/risk";

// Dispatch map — routes incoming WS messages to store actions
const DISPATCH: Record<string, (data: unknown) => void> = {
  tick: (data) => {
    const d = data as { symbol: string; ltp: number; volume: number; bid?: number; ask?: number; timestamp: string; change?: number; change_percent?: number };
    useMarketStore.getState().updateTick({
      symbol: d.symbol,
      price: d.ltp,
      volume: d.volume,
      bid: d.bid ?? 0,
      ask: d.ask ?? 0,
      timestamp: new Date(d.timestamp).getTime(),
      change: d.change ?? 0,
      change_percent: d.change_percent ?? 0,
    });
  },
  candle: (data) => {
    const d = data as { symbol: string; timestamp: string; open: number; high: number; low: number; close: number; volume: number };
    useMarketStore.getState().updateCandle(d.symbol, {
      time: Math.floor(new Date(d.timestamp).getTime() / 1000),
      open: d.open,
      high: d.high,
      low: d.low,
      close: d.close,
      volume: d.volume,
    });
  },
  order: (data) => {
    const order = data as Order;
    useTradingStore.getState().upsertOrder(order);
    const status = (order.status ?? "").toLowerCase();
    const symbol = order.symbol ?? "";
    let type: "order" | "fill" = "order";
    let message = `Order: ${order.side} ${order.quantity} ${symbol}`;
    if (status.includes("fill")) {
      type = "fill";
      message = `Filled: ${order.side} ${order.quantity} ${symbol}`;
    } else if (status.includes("cancel")) {
      message = `Cancelled: ${symbol}`;
    } else if (status.includes("reject")) {
      message = `Rejected: ${symbol}`;
    }
    useTradingStore.getState().addActivity({ type, message, symbol, strategy_id: order.strategy_id });
  },
  position: (data) => {
    const position = data as Position;
    useTradingStore.getState().upsertPosition(position);
  },
  signal: (data) => {
    const signal = data as Signal;
    useTradingStore.getState().addSignal(signal);
    useTradingStore.getState().addActivity({
      type: "signal",
      message: `Signal: ${signal.side} ${signal.symbol} (${(signal.confidence * 100).toFixed(0)}%)`,
      symbol: signal.symbol,
      strategy_id: signal.strategy_id,
    });
  },
  fill: (data) => {
    const fill = data as Fill;
    useTradingStore.getState().addFill(fill);
    useTradingStore.getState().addActivity({
      type: "fill",
      message: `Fill: ${fill.side} ${fill.quantity} ${fill.symbol} @ ₹${fill.price}`,
      symbol: fill.symbol,
    });
  },
  kill_switch: (data) => {
    const ks = data as KillSwitchState;
    useTradingStore.getState().setKillSwitch(ks);
    useTradingStore.getState().addActivity({
      type: "risk_event",
      message: ks.triggered ? `KILL SWITCH ACTIVATED: ${ks.reason}` : "Kill switch reset",
    });
  },
  strategy_status: (data) => {
    const d = data as { strategy_id: string; status: string; message?: string };
    useTradingStore.getState().addActivity({
      type: "strategy_status",
      message: `Strategy ${d.status}: ${d.strategy_id}${d.message ? ` — ${d.message}` : ""}`,
      strategy_id: d.strategy_id,
    });
  },
  risk_event: (data) => {
    const d = data as { message: string; symbol?: string };
    useTradingStore.getState().addActivity({
      type: "risk_event",
      message: d.message,
      symbol: d.symbol,
    });
  },
  pong: () => {
    useConnectionStore.getState().updateLastPong(Date.now());
  },
};

class WebSocketManager {
  private ws: WebSocket | null = null;
  private token: string | null = null;
  private reconnectAttempts = 0;
  private maxReconnectDelay = 30000;
  private reconnectTimeout: ReturnType<typeof setTimeout> | null = null;
  private pingInterval: ReturnType<typeof setInterval> | null = null;
  private pongTimeout: ReturnType<typeof setTimeout> | null = null;
  private isConnecting = false;
  private shouldReconnect = true;

  connect(token: string): void {
    if (this.isConnecting || (this.ws && this.ws.readyState === WebSocket.CONNECTING)) return;
    this.token = token;
    this.shouldReconnect = true;
    this.isConnecting = true;

    try {
      this.ws = new WebSocket(getWsUrl());

      this.ws.onopen = () => {
        this.isConnecting = false;
        this.reconnectAttempts = 0;
        useConnectionStore.getState().setStatus("connected");
        useConnectionStore.getState().resetReconnect();
        if (this.token) this.send({ type: "auth", token: this.token });
        this.startHeartbeat();
      };

      this.ws.onmessage = (event) => this.handleMessage(event.data);

      this.ws.onerror = () => { this.isConnecting = false; };

      this.ws.onclose = () => {
        this.isConnecting = false;
        this.stopHeartbeat();
        useConnectionStore.getState().setStatus("disconnected");
        if (this.shouldReconnect) this.scheduleReconnect();
      };
    } catch {
      this.isConnecting = false;
      if (this.shouldReconnect) this.scheduleReconnect();
    }
  }

  disconnect(): void {
    this.shouldReconnect = false;
    this.stopHeartbeat();
    if (this.reconnectTimeout) { clearTimeout(this.reconnectTimeout); this.reconnectTimeout = null; }
    if (this.ws) { this.ws.close(); this.ws = null; }
    useConnectionStore.getState().setStatus("disconnected");
  }

  subscribe(channel: "ticks" | "orders" | "positions" | "strategy_status", symbols?: string[]): void {
    this.send({ type: "subscribe", channel, symbols });
  }

  unsubscribe(channel: "ticks" | "orders" | "positions" | "strategy_status", symbols?: string[]): void {
    this.send({ type: "unsubscribe", channel, symbols });
  }

  private send(message: WSOutgoingMessage): void {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(message));
    }
  }

  private handleMessage(raw: string): void {
    try {
      const message = JSON.parse(raw) as { type: string; data?: unknown; payload?: unknown };
      // Clear pong timeout on any pong response
      if (message.type === "pong") {
        if (this.pongTimeout) { clearTimeout(this.pongTimeout); this.pongTimeout = null; }
      }
      const handler = DISPATCH[message.type];
      if (handler) handler(message.data ?? message.payload);
    } catch { /* ignore parse errors */ }
  }

  private startHeartbeat(): void {
    this.stopHeartbeat();
    this.pingInterval = setInterval(() => {
      this.send({ type: "ping", timestamp: Date.now() });
      this.pongTimeout = setTimeout(() => { this.ws?.close(); }, 10000);
    }, 30000);
  }

  private stopHeartbeat(): void {
    if (this.pingInterval) { clearInterval(this.pingInterval); this.pingInterval = null; }
    if (this.pongTimeout) { clearTimeout(this.pongTimeout); this.pongTimeout = null; }
  }

  private scheduleReconnect(): void {
    if (this.reconnectTimeout) clearTimeout(this.reconnectTimeout);
    useConnectionStore.getState().setStatus("reconnecting");
    useConnectionStore.getState().incrementReconnect();
    this.reconnectAttempts++;
    const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts - 1), this.maxReconnectDelay) + Math.random() * 500;
    this.reconnectTimeout = setTimeout(() => {
      if (this.token && this.shouldReconnect) this.connect(this.token);
    }, delay);
  }
}

export const wsManager = new WebSocketManager();
