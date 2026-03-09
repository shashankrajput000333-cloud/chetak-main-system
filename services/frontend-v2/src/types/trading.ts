export interface Order {
  id: string;
  order_id: string;
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  price: number;
  order_type: "MARKET" | "LIMIT" | "SL" | "SL-M";
  product_type: "MIS" | "CNC" | "NRML";
  status: OrderStatus;
  strategy_id: string;
  algo_id: string;
  broker_order_id?: string;
  filled_quantity: number;
  avg_fill_price: number;
  fees: number;
  created_at: string;
  updated_at: string;
}

export type OrderStatus = "new" | "submitted" | "partial" | "filled" | "cancelled" | "rejected";

export interface Position {
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  avg_entry_price: number;
  ltp: number;
  pnl: number;
  pnl_percent: number;
  strategy_id: string;
  product_type: string;
}

export interface Signal {
  id: string;
  symbol: string;
  side: "BUY" | "SELL";
  confidence: number;
  strategy_id: string;
  strategy_name: string;
  timestamp: string;
  indicators: Record<string, number>;
}

export interface Fill {
  id: string;
  order_id: string;
  symbol: string;
  side: "BUY" | "SELL";
  quantity: number;
  price: number;
  fees: number;
  timestamp: string;
  broker_fill_id: string;
}
