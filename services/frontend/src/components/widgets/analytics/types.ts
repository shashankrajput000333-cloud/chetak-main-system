/**
 * Shared TypeScript types for Analytics tearsheet widgets.
 */

/** A single point on the cumulative returns time series */
export interface CumulativeReturnPoint {
  date: string;
  strategy: number;
  benchmark: number;
}

/** A single point on the drawdown time series */
export interface DrawdownPoint {
  date: string;
  drawdown: number;
}

/** QQ plot data from the backend */
export interface QQPlotData {
  theoretical: number[];
  observed: number[];
  excess_kurtosis: number;
}

/** A single year's return */
export interface YearlyReturnEntry {
  year: number | string;
  return_pct: number;
}

/** Brinson-Fachler factor attribution time series point */
export interface AttributionPoint {
  date: string;
  allocation: number;
  selection: number;
  interaction: number;
}

/** Daily return entry for calendar heatmap and violin */
export interface DailyReturn {
  date: string;
  return_pct: number;
}

/** Tearsheet summary stats */
export interface TearsheetSummary {
  gross_pnl: number;
  brokerage: number;
  stt: number;
  exchange_fees: number;
  gst: number;
  sebi_fee: number;
  stamp_duty: number;
  slippage: number;
  net_pnl: number;
}

/** Capital flow data for Sankey diagram */
export interface CapitalFlowData {
  initial_capital: number;
  strategy_allocations: Array<{ name: string; amount: number }>;
  realized_pnl: number;
  unrealized_pnl: number;
  total_fees: number;
  net_value: number;
}

/** Full tearsheet response */
export interface TearsheetData {
  cumulative_returns: CumulativeReturnPoint[];
  drawdown_series: DrawdownPoint[];
  daily_returns: DailyReturn[];
  summary: TearsheetSummary;
  capital_flow?: CapitalFlowData;
}

/** Strategy option for selector */
export interface StrategyOption {
  id: string;
  name: string;
}
