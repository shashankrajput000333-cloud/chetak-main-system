/**
 * Factory functions for generating test data.
 */

// ============================================================
// AUTH
// ============================================================

export interface MockUser {
  username: string;
  role: "admin" | "trader" | "viewer";
  token: string;
}

export function createMockUser(overrides: Partial<MockUser> = {}): MockUser {
  return {
    username: "testuser",
    role: "trader",
    token: `mock-token-${Date.now()}`,
    ...overrides,
  };
}

// ============================================================
// ORDERS
// ============================================================

export interface MockOrder {
  id: string;
  symbol: string;
  side: "buy" | "sell";
  quantity: number;
  price_paisa: number;
  status: "pending" | "filled" | "cancelled" | "rejected";
  order_type: "market" | "limit" | "stop" | "stop_limit";
  created_at: string;
  filled_at?: string;
}

let orderIdSeq = 1;

export function createMockOrder(overrides: Partial<MockOrder> = {}): MockOrder {
  return {
    id: `ORD-${String(orderIdSeq++).padStart(6, "0")}`,
    symbol: "RELIANCE",
    side: "buy",
    quantity: 100,
    price_paisa: 250000,
    status: "pending",
    order_type: "limit",
    created_at: new Date().toISOString(),
    ...overrides,
  };
}

export function createMockOrders(count: number): MockOrder[] {
  return Array.from({ length: count }, (_, i) =>
    createMockOrder({
      symbol: ["RELIANCE", "TCS", "INFY", "HDFC", "ICICIBANK"][i % 5],
      side: i % 2 === 0 ? "buy" : "sell",
    })
  );
}

// ============================================================
// POSITIONS
// ============================================================

export interface MockPosition {
  symbol: string;
  quantity: number;
  avg_price_paisa: number;
  current_price_paisa: number;
  unrealized_pnl_paisa: number;
  side: "long" | "short";
}

export function createMockPosition(
  overrides: Partial<MockPosition> = {}
): MockPosition {
  const avgPrice = overrides.avg_price_paisa ?? 250000;
  const currentPrice = overrides.current_price_paisa ?? 255000;
  const quantity = overrides.quantity ?? 100;
  const side = overrides.side ?? "long";
  const pnl =
    side === "long"
      ? (currentPrice - avgPrice) * quantity
      : (avgPrice - currentPrice) * quantity;

  return {
    symbol: "RELIANCE",
    quantity,
    avg_price_paisa: avgPrice,
    current_price_paisa: currentPrice,
    unrealized_pnl_paisa: pnl,
    side,
    ...overrides,
  };
}

export function createMockPositions(count: number): MockPosition[] {
  const symbols = ["RELIANCE", "TCS", "INFY", "HDFC", "ICICIBANK"];
  return Array.from({ length: count }, (_, i) =>
    createMockPosition({
      symbol: symbols[i % symbols.length],
      side: i % 2 === 0 ? "long" : "short",
    })
  );
}

// ============================================================
// STRATEGIES
// ============================================================

export interface MockStrategy {
  id: string;
  name: string;
  description: string;
  type: string;
  status: "active" | "inactive" | "deployed";
  parameters: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

let strategyIdSeq = 1;

export function createMockStrategy(
  overrides: Partial<MockStrategy> = {}
): MockStrategy {
  return {
    id: `strat-${String(strategyIdSeq++).padStart(3, "0")}`,
    name: "Test Strategy",
    description: "A test strategy for unit testing",
    type: "momentum",
    status: "active",
    parameters: { fast_period: 9, slow_period: 21 },
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    ...overrides,
  };
}

export function createMockStrategies(count: number): MockStrategy[] {
  const types = ["momentum", "mean_reversion", "breakout", "scalping"];
  const statuses: Array<"active" | "inactive" | "deployed"> = [
    "active",
    "inactive",
    "deployed",
  ];

  return Array.from({ length: count }, (_, i) =>
    createMockStrategy({
      name: `Strategy ${i + 1}`,
      type: types[i % types.length],
      status: statuses[i % statuses.length],
    })
  );
}

// ============================================================
// BROKERS
// ============================================================

export interface MockBrokerStatus {
  name: string;
  connected: boolean;
  last_heartbeat: string | null;
  active_subscriptions: number;
}

export function createMockBrokerStatus(
  overrides: Partial<MockBrokerStatus> = {}
): MockBrokerStatus {
  return {
    name: "fyers",
    connected: true,
    last_heartbeat: new Date().toISOString(),
    active_subscriptions: 10,
    ...overrides,
  };
}

export function createMockBrokers(): MockBrokerStatus[] {
  return [
    createMockBrokerStatus({ name: "fyers", connected: true }),
    createMockBrokerStatus({ name: "zerodha", connected: true }),
    createMockBrokerStatus({ name: "upstox", connected: false }),
    createMockBrokerStatus({ name: "shoonya", connected: false }),
  ];
}

// ============================================================
// MARKET DATA
// ============================================================

export interface MockTick {
  symbol: string;
  ltp_paisa: number;
  volume: number;
  timestamp: string;
  bid_paisa?: number;
  ask_paisa?: number;
}

export function createMockTick(overrides: Partial<MockTick> = {}): MockTick {
  const ltp = overrides.ltp_paisa ?? 250000;
  return {
    symbol: "RELIANCE",
    ltp_paisa: ltp,
    volume: 10000,
    timestamp: new Date().toISOString(),
    bid_paisa: ltp - 50,
    ask_paisa: ltp + 50,
    ...overrides,
  };
}

export interface MockOHLCV {
  symbol: string;
  open_paisa: number;
  high_paisa: number;
  low_paisa: number;
  close_paisa: number;
  volume: number;
  timestamp: string;
}

export function createMockOHLCV(overrides: Partial<MockOHLCV> = {}): MockOHLCV {
  const base = overrides.open_paisa ?? 250000;
  return {
    symbol: "RELIANCE",
    open_paisa: base,
    high_paisa: base + 5000,
    low_paisa: base - 3000,
    close_paisa: base + 2000,
    volume: 100000,
    timestamp: new Date().toISOString(),
    ...overrides,
  };
}

// ============================================================
// BACKTEST
// ============================================================

export interface MockBacktestResult {
  strategy_id: string;
  start_date: string;
  end_date: string;
  initial_capital_paisa: number;
  final_capital_paisa: number;
  total_trades: number;
  winning_trades: number;
  losing_trades: number;
  max_drawdown_pct: number;
  sharpe_ratio: number;
  trades: Array<{
    entry_time: string;
    exit_time: string;
    symbol: string;
    side: "buy" | "sell";
    entry_price_paisa: number;
    exit_price_paisa: number;
    quantity: number;
    pnl_paisa: number;
  }>;
}

export function createMockBacktestResult(
  overrides: Partial<MockBacktestResult> = {}
): MockBacktestResult {
  return {
    strategy_id: "strat-001",
    start_date: "2024-01-01",
    end_date: "2024-01-31",
    initial_capital_paisa: 10000000,
    final_capital_paisa: 10500000,
    total_trades: 50,
    winning_trades: 30,
    losing_trades: 20,
    max_drawdown_pct: 5.2,
    sharpe_ratio: 1.8,
    trades: [],
    ...overrides,
  };
}

// ============================================================
// RESET HELPERS
// ============================================================

export function resetTestDataSequences(): void {
  orderIdSeq = 1;
  strategyIdSeq = 1;
}
