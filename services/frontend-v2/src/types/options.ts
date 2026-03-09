export interface GreeksRequest {
  symbol: string;
  strike: number;
  expiry: string;
  option_type: "CE" | "PE";
  spot_price?: number;
  volatility?: number;
  risk_free_rate?: number;
}

export interface GreeksResult {
  delta: number;
  gamma: number;
  theta: number;
  vega: number;
  rho: number;
  premium: number;
  iv: number;
}

export interface PayoffLeg {
  option_type: "CE" | "PE";
  strike: number;
  quantity: number;
  premium: number;
  side: "BUY" | "SELL";
}

export interface PayoffRequest {
  legs: PayoffLeg[];
  spot_price: number;
  range_pct?: number;
}

export interface PayoffResult {
  prices: number[];
  payoff: number[];
  breakeven: number[];
  max_profit: number | null;
  max_loss: number | null;
}

export interface OptionChainEntry {
  strike: number;
  ce_premium: number;
  pe_premium: number;
  ce_oi: number;
  pe_oi: number;
  ce_iv: number;
  pe_iv: number;
  ce_delta: number;
  pe_delta: number;
}
