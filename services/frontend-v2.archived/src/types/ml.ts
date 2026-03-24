export interface MLStatus {
  anomaly_detector: ComponentStatus;
  drift_monitor: ComponentStatus;
  model_server: ComponentStatus;
}

export interface ComponentStatus {
  active: boolean;
  last_run: string | null;
  metrics: Record<string, number>;
}

export interface DriftStatus {
  strategy_id: string;
  is_drifted: boolean;
  psi_score: number;
  drifted_features: string[];
  last_checked: string;
  reference_window: number;
}

export interface InferenceRecord {
  strategy_id: string;
  symbol: string;
  prediction: number;
  confidence: number;
  features: Record<string, number>;
  timestamp: string;
  model_version: string;
}

export interface ModelInfo {
  model_id: string;
  strategy_id: string;
  model_type: string;
  version: number;
  accuracy: number;
  sharpe: number;
  created_at: string;
  is_champion: boolean;
}

export interface TrainingStatus {
  stage: string;
  progress_pct: number;
  current_strategy?: string;
  last_completed: string | null;
  next_scheduled: string | null;
}

export interface ReportCard {
  daily_pnl: number;
  weekly_pnl: number;
  accuracy_timeline: { date: string; accuracy: number }[];
  strategy_performance: { strategy_id: string; pnl: number; trades: number }[];
  regime_heatmap: { regime: string; pnl: number; trades: number }[];
}

export interface LearningEntry {
  date: string;
  strategy_id: string;
  action: string;
  details: string;
  impact: number;
}

export interface BattlePlan {
  regime: string;
  allocations: { strategy_id: string; weight: number; reason: string }[];
  meta_labeler_active: boolean;
  position_sizer: string;
  risk_budget: number;
}
