import api from "@/api/client";

export interface MlPipelineStatus {
  anomaly_detector: {
    active: boolean;
    warmup_current: number;
    warmup_required: number;
    threshold: number;
  };
  drift_monitor: {
    active: boolean;
    reference_set: boolean;
    reference_samples: number;
  };
  model_server: {
    champion: { name: string; version: string; accuracy: number; predictions: number } | null;
    challenger: { name: string; version: string; accuracy: number; predictions: number } | null;
  };
  adaptive_sizer: {
    active: boolean;
    current_penalty: number;
  };
}

export interface DriftFeature {
  feature: string;
  psi: number;
  severity: "ok" | "warn" | "high";
}

export interface DriftStatus {
  strategy_id: string;
  features: DriftFeature[];
  overall_penalty: number;
}

export interface InferenceRecord {
  timestamp: string;
  symbol: string;
  model_score: number;
  anomaly_penalty: number;
  drift_penalty: number;
  regime_penalty: number;
  correlation_penalty: number;
  final_confidence: number;
  quantity: number;
  signal: "BUY" | "SELL" | "HOLD";
}

export interface InferenceHistory {
  strategy_id: string;
  records: InferenceRecord[];
}

export type RegimeType = "low_vol" | "trending" | "high_vol" | "crisis" | "unknown";

export interface RegimeState {
  regime: RegimeType;
  confidence: number;
  timestamp: string;
  features?: Record<string, number>;
}

export const mlApi = {
  getStatus: () =>
    api.get<MlPipelineStatus>("/ml/status"),

  getDrift: (strategyId: string) =>
    api.get<DriftStatus>(`/ml/drift/${strategyId}`),

  getInferences: (strategyId: string, lastN = 50) =>
    api.get<InferenceHistory>(`/ml/inference/${strategyId}`, {
      params: { last_n: lastN },
    }),

  getRegimeState: () =>
    api.get<RegimeState>("/ml/regime-state"),
};
