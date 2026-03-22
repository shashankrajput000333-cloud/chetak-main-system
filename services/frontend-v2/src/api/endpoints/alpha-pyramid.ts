import { z } from "zod";
import api from "@/api/client";

// ─── Zod Schemas (runtime validation) ──────────────────────────────

const UniverseRankingSchema = z.object({
  rank: z.number(),
  symbol: z.string(),
  predicted_return: z.number(),
  sector: z.string(),
  confidence: z.number(),
  selected: z.boolean(),
});

const UniverseResponseSchema = z.object({
  rankings: z.array(UniverseRankingSchema),
  selected_count: z.number(),
});

const LayerEntrySchema = z.object({
  layer: z.string(),
  sharpe_contribution: z.number(),
  feature_count: z.number(),
});

const LayersResponseSchema = z.object({
  layers: z.array(LayerEntrySchema),
  total_sharpe: z.number(),
});

const FeatureStatusResponseSchema = z.object({
  total_vectors: z.number(),
  symbols_covered: z.number(),
  latest: z.string(),
  version: z.string(),
});

const FeatureImportanceSchema = z.object({
  feature: z.string(),
  importance: z.number(),
});

const FreshnessSymbolSchema = z.object({
  symbol: z.string(),
  latest: z.string().nullable(),
  age_minutes: z.number(),
  stale: z.boolean(),
});

const FreshnessResponseSchema = z.object({
  symbols: z.array(FreshnessSymbolSchema),
  stale_count: z.number(),
});

const ModelEntrySchema = z.object({
  symbol: z.string(),
  model_type: z.string(),
  version: z.string(),
  cv_log_loss: z.number(),
  created_at: z.string(),
});

const ReconciliationEntrySchema = z.object({
  date: z.string(),
  accuracy: z.number(),
  profit_factor: z.number(),
  sharpe_estimate: z.number(),
});

const ReconciliationResponseSchema = z.object({
  entries: z.array(ReconciliationEntrySchema),
  overall_accuracy: z.number(),
  period_days: z.number(),
});

const BacktestComparisonSchema = z.object({
  backtest_sharpe: z.number(),
  live_sharpe: z.number(),
  gap: z.number(),
});

const DecayCurvePointSchema = z.object({
  minutes_after_signal: z.number(),
  remaining_alpha_pct: z.number(),
});

const AlphaDecayResponseSchema = z.object({
  decay_half_life_min: z.number(),
  decay_curve: z.array(DecayCurvePointSchema),
});

const SectorEntrySchema = z.object({
  sector: z.string(),
  avg_alpha: z.number(),
  stock_count: z.number(),
  top_stock: z.string(),
});

const SectorsResponseSchema = z.object({
  sectors: z.array(SectorEntrySchema),
  date: z.string(),
});

const PipelineResponseSchema = z.object({
  active_symbols: z.number(),
  signals_today: z.number(),
  avg_latency_ms: z.number(),
});

// ─── Response Types (inferred from Zod for single source of truth) ─

export type UniverseRanking = z.infer<typeof UniverseRankingSchema>;
export type UniverseResponse = z.infer<typeof UniverseResponseSchema>;
export type LayerEntry = z.infer<typeof LayerEntrySchema>;
export type LayersResponse = z.infer<typeof LayersResponseSchema>;
export type FeatureStatusResponse = z.infer<typeof FeatureStatusResponseSchema>;
export type FeatureImportance = z.infer<typeof FeatureImportanceSchema>;
export type FreshnessSymbol = z.infer<typeof FreshnessSymbolSchema>;
export type FreshnessResponse = z.infer<typeof FreshnessResponseSchema>;
export type ModelEntry = z.infer<typeof ModelEntrySchema>;
export type ReconciliationEntry = z.infer<typeof ReconciliationEntrySchema>;
export type ReconciliationResponse = z.infer<typeof ReconciliationResponseSchema>;
export type BacktestComparison = z.infer<typeof BacktestComparisonSchema>;
export type DecayCurvePoint = z.infer<typeof DecayCurvePointSchema>;
export type AlphaDecayResponse = z.infer<typeof AlphaDecayResponseSchema>;
export type SectorEntry = z.infer<typeof SectorEntrySchema>;
export type SectorsResponse = z.infer<typeof SectorsResponseSchema>;
export type PipelineResponse = z.infer<typeof PipelineResponseSchema>;

// ─── API Methods (with Zod runtime validation) ─────────────────────

export const alphaPyramidApi = {
  getUniverse: async (limit = 200) => {
    const response = await api.get("/alpha-pyramid/universe", { params: { limit } });
    return { ...response, data: UniverseResponseSchema.parse(response.data) };
  },

  getLayers: async () => {
    const response = await api.get("/alpha-pyramid/layers");
    return { ...response, data: LayersResponseSchema.parse(response.data) };
  },

  getFeatureStatus: async () => {
    const response = await api.get("/alpha-pyramid/features/status");
    return { ...response, data: FeatureStatusResponseSchema.parse(response.data) };
  },

  getFeatureImportance: async (modelVersion = "latest") => {
    const response = await api.get("/alpha-pyramid/features/importance", {
      params: { model_version: modelVersion },
    });
    return { ...response, data: z.array(FeatureImportanceSchema).parse(response.data) };
  },

  getFeatureFreshness: async () => {
    const response = await api.get("/alpha-pyramid/features/freshness");
    return { ...response, data: FreshnessResponseSchema.parse(response.data) };
  },

  getModels: async () => {
    const response = await api.get("/alpha-pyramid/models");
    return { ...response, data: z.array(ModelEntrySchema).parse(response.data) };
  },

  getReconciliation: async (days = 30) => {
    const response = await api.get("/alpha-pyramid/reconciliation", {
      params: { days },
    });
    return { ...response, data: ReconciliationResponseSchema.parse(response.data) };
  },

  getBacktestComparison: async () => {
    const response = await api.get("/alpha-pyramid/backtest-comparison");
    return { ...response, data: BacktestComparisonSchema.parse(response.data) };
  },

  getAlphaDecay: async (strategyId: string) => {
    const response = await api.get("/alpha-pyramid/alpha-decay", {
      params: { strategy_id: strategyId },
    });
    return { ...response, data: AlphaDecayResponseSchema.parse(response.data) };
  },

  getSectors: async () => {
    const response = await api.get("/alpha-pyramid/sectors");
    return { ...response, data: SectorsResponseSchema.parse(response.data) };
  },

  getPipeline: async () => {
    const response = await api.get("/alpha-pyramid/pipeline");
    return { ...response, data: PipelineResponseSchema.parse(response.data) };
  },
};
