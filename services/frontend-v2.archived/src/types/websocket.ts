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

export type WSOutgoingMessage = WSAuthMessage | WSSubscribeMessage | WSUnsubscribeMessage | { type: "ping"; timestamp: number };

export type WSMessageType = "tick" | "candle" | "order" | "position" | "fill" | "signal" | "strategy_status" | "kill_switch" | "risk_event" | "pong";

export interface WSIncomingMessage {
  type: WSMessageType;
  data: unknown;
}
