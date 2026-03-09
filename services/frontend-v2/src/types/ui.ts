import type { TabType } from "@/lib/constants";

export interface Tab {
  id: string;
  type: TabType;
  label: string;
  icon: string;
  closeable: boolean;
  params?: Record<string, unknown>;
}

export type Density = "compact" | "normal" | "relaxed";

export type ConnectionStatus = "connected" | "disconnected" | "reconnecting";

export interface Notification {
  id: string;
  type: "info" | "success" | "warning" | "error";
  title: string;
  message?: string;
  timestamp: number;
}

export interface ActivityEvent {
  id: string;
  type: "signal" | "order" | "fill" | "risk_event" | "regime_change" | "strategy_status" | "system";
  message: string;
  symbol?: string;
  strategy_id?: string;
  timestamp: number;
  metadata?: Record<string, unknown>;
}
