import api from "@/api/client";

// ─── Response Types ────────────────────────────────────────────────

export interface UniverseRanking {
  rank: number;
  symbol: string;
  predicted_return: number;
  sector: string;
  confidence: number;
  selected: boolean;
}

export interface UniverseResponse {
  rankings: UniverseRanking[];
  selected_count: number;
}

export interface LayerEntry {
  layer: string;
  sharpe_contribution: number;
  feature_count: number;
}

export interface LayersResponse {
  layers: LayerEntry[];
  total_sharpe: number;
}

export interface FeatureStatusResponse {
  total_vectors: number;
  symbols_covered: number;
  latest: string;
  version: string;
}

export interface FeatureImportance {
  feature: string;
  importance: number;
}

export interface FreshnessSymbol {
  symbol: string;
  latest: string | null;
  age_minutes: number;
  stale: boolean;
}

export interface FreshnessResponse {
  symbols: FreshnessSymbol[];
  stale_count: number;
}

export interface ModelEntry {
  symbol: string;
  model_type: string;
  version: string;
  cv_log_loss: number;
  created_at: string;
}

export interface ReconciliationEntry {
  date: string;
  accuracy: number;
  profit_factor: number;
  sharpe_estimate: number;
}

export interface ReconciliationResponse {
  entries: ReconciliationEntry[];
  overall_accuracy: number;
  period_days: number;
}

export interface BacktestComparison {
  backtest_sharpe: number;
  live_sharpe: number;
  gap: number;
}

export interface DecayCurvePoint {
  minutes_after_signal: number;
  remaining_alpha_pct: number;
}

export interface AlphaDecayResponse {
  decay_half_life_min: number;
  decay_curve: DecayCurvePoint[];
}

export interface SectorEntry {
  sector: string;
  avg_alpha: number;
  stock_count: number;
  top_stock: string;
}

export interface SectorsResponse {
  sectors: SectorEntry[];
  date: string;
}

export interface PipelineResponse {
  active_symbols: number;
  signals_today: number;
  avg_latency_ms: number;
}

// ─── API Methods ───────────────────────────────────────────────────

export const alphaPyramidApi = {
  getUniverse: (limit = 200) =>
    api.get<UniverseResponse>("/alpha-pyramid/universe", { params: { limit } }),

  getLayers: () =>
    api.get<LayersResponse>("/alpha-pyramid/layers"),

  getFeatureStatus: () =>
    api.get<FeatureStatusResponse>("/alpha-pyramid/features/status"),

  getFeatureImportance: (modelVersion = "latest") =>
    api.get<FeatureImportance[]>("/alpha-pyramid/features/importance", {
      params: { model_version: modelVersion },
    }),

  getFeatureFreshness: () =>
    api.get<FreshnessResponse>("/alpha-pyramid/features/freshness"),

  getModels: () =>
    api.get<ModelEntry[]>("/alpha-pyramid/models"),

  getReconciliation: (days = 30) =>
    api.get<ReconciliationResponse>("/alpha-pyramid/reconciliation", {
      params: { days },
    }),

  getBacktestComparison: () =>
    api.get<BacktestComparison>("/alpha-pyramid/backtest-comparison"),

  getAlphaDecay: (strategyId: string) =>
    api.get<AlphaDecayResponse>("/alpha-pyramid/alpha-decay", {
      params: { strategy_id: strategyId },
    }),

  getSectors: () =>
    api.get<SectorsResponse>("/alpha-pyramid/sectors"),

  getPipeline: () =>
    api.get<PipelineResponse>("/alpha-pyramid/pipeline"),
};
