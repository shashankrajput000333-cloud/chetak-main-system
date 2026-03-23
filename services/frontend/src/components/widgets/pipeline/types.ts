/**
 * Pipeline Observatory types and static task definitions.
 *
 * Task definitions mirror the Celery Beat schedule in
 * services/worker/src/celery_app.py — each task has a name,
 * display label, schedule description, queue, and group
 * (for DAG column placement).
 */

export type TaskStatus =
  | "completed"
  | "failed"
  | "running"
  | "skipped"
  | "revoked"
  | "pending";

export type TaskGroup =
  | "pre_market"
  | "market_hours"
  | "post_market"
  | "evening"
  | "maintenance";

export interface TaskDefinition {
  /** Celery task name (as registered in beat_schedule) */
  taskName: string;
  /** Short display label */
  label: string;
  /** Schedule description in IST */
  schedule: string;
  /** Celery queue */
  queue: string;
  /** DAG column group */
  group: TaskGroup;
  /** Task names this depends on (for edge generation) */
  dependsOn: string[];
}

export const GROUP_LABELS: Record<TaskGroup, string> = {
  pre_market: "Pre-Market (06:00-09:15)",
  market_hours: "Market Hours (09:15-15:30)",
  post_market: "Post-Market (15:30-16:30)",
  evening: "Evening (16:30-00:00)",
  maintenance: "Maintenance (01:00-08:00)",
};

export const GROUP_COLORS: Record<TaskGroup, string> = {
  pre_market: "#6366f1",    // indigo
  market_hours: "#22c55e",  // green
  post_market: "#f59e0b",   // amber
  evening: "#3b82f6",       // blue
  maintenance: "#8b5cf6",   // violet
};

export const STATUS_COLORS: Record<TaskStatus, string> = {
  completed: "var(--color-profit)",
  failed: "var(--color-loss)",
  running: "#f59e0b",
  skipped: "#3b82f6",
  revoked: "#8888a0",
  pending: "#55556a",
};

export const STATUS_BG_COLORS: Record<TaskStatus, string> = {
  completed: "rgba(0, 200, 83, 0.15)",
  failed: "rgba(255, 23, 68, 0.15)",
  running: "rgba(245, 158, 11, 0.20)",
  skipped: "rgba(59, 130, 246, 0.15)",
  revoked: "rgba(136, 136, 160, 0.15)",
  pending: "rgba(85, 85, 106, 0.10)",
};

/**
 * Static task definitions derived from Celery Beat schedule.
 * 25 tasks organized into 5 time-based groups with dependency edges.
 */
export const TASK_DEFINITIONS: TaskDefinition[] = [
  // ── Pre-Market ───────────────────────────────────────────
  {
    taskName: "worker.ensure_ml_ready",
    label: "ML Readiness",
    schedule: "08:00 IST",
    queue: "ml_training",
    group: "pre_market",
    dependsOn: [],
  },
  {
    taskName: "worker.sync_instruments",
    label: "Instrument Sync",
    schedule: "08:30 IST",
    queue: "data",
    group: "pre_market",
    dependsOn: [],
  },
  {
    taskName: "tasks.scanner_tasks.run_premarket_scan",
    label: "Pre-Market Scanner",
    schedule: "08:30 IST",
    queue: "data",
    group: "pre_market",
    dependsOn: ["worker.sync_instruments"],
  },
  {
    taskName: "worker.rank_universe_premarket",
    label: "Universe Ranking",
    schedule: "08:30 IST",
    queue: "ml_training",
    group: "pre_market",
    dependsOn: ["worker.ensure_ml_ready"],
  },

  // ── Market Hours ─────────────────────────────────────────
  {
    taskName: "worker.aggregate_ohlcv_1m",
    label: "OHLCV 1m Agg",
    schedule: "Every 1m",
    queue: "data",
    group: "market_hours",
    dependsOn: [],
  },
  {
    taskName: "worker.aggregate_ohlcv_5m",
    label: "OHLCV 5m Agg",
    schedule: "Every 5m",
    queue: "data",
    group: "market_hours",
    dependsOn: ["worker.aggregate_ohlcv_1m"],
  },
  {
    taskName: "worker.reconcile_intraday",
    label: "Intraday Recon",
    schedule: "Every 5m",
    queue: "data",
    group: "market_hours",
    dependsOn: [],
  },
  {
    taskName: "worker.reconcile_orders",
    label: "Order Recon",
    schedule: "Every 5m",
    queue: "orders",
    group: "market_hours",
    dependsOn: [],
  },
  {
    taskName: "worker.health_check",
    label: "Health Check",
    schedule: "Every 2m",
    queue: "maintenance",
    group: "market_hours",
    dependsOn: [],
  },
  {
    taskName: "tasks.risk_tasks.compute_portfolio_var",
    label: "VaR Monitor",
    schedule: "Every 5m",
    queue: "compliance",
    group: "market_hours",
    dependsOn: [],
  },
  {
    taskName: "tasks.sentiment_tasks.score_news_sentiment",
    label: "News Sentiment",
    schedule: "Every 30m (09-16)",
    queue: "data",
    group: "market_hours",
    dependsOn: [],
  },
  {
    taskName: "worker.rank_universe_intraday",
    label: "Universe Re-rank",
    schedule: "Every 15m",
    queue: "ml_training",
    group: "market_hours",
    dependsOn: [],
  },

  // ── Post-Market ──────────────────────────────────────────
  {
    taskName: "worker.eod_settlement",
    label: "EOD Settlement",
    schedule: "15:35 IST",
    queue: "orders",
    group: "post_market",
    dependsOn: [],
  },
  {
    taskName: "worker.send_eod_summary",
    label: "EOD Summary",
    schedule: "15:45 IST",
    queue: "notifications",
    group: "post_market",
    dependsOn: ["worker.eod_settlement"],
  },
  {
    taskName: "worker.send_daily_narrative",
    label: "Daily Narrative",
    schedule: "15:50 IST",
    queue: "notifications",
    group: "post_market",
    dependsOn: ["worker.send_eod_summary"],
  },
  {
    taskName: "worker.generate_compliance_report",
    label: "Compliance Report",
    schedule: "Fri 16:00 IST",
    queue: "notifications",
    group: "post_market",
    dependsOn: ["worker.eod_settlement"],
  },
  {
    taskName: "tasks.attribution_tasks.compute_attribution",
    label: "Factor Attribution",
    schedule: "16:15 IST",
    queue: "data",
    group: "post_market",
    dependsOn: ["worker.eod_settlement"],
  },
  {
    taskName: "worker.trigger_compression",
    label: "DB Compression",
    schedule: "16:00 IST",
    queue: "maintenance",
    group: "post_market",
    dependsOn: [],
  },

  // ── Evening ──────────────────────────────────────────────
  {
    taskName: "worker.download_historical_data",
    label: "Historical Download",
    schedule: "16:30 IST",
    queue: "data",
    group: "evening",
    dependsOn: [],
  },
  {
    taskName: "worker.daily_learning",
    label: "Daily Learning",
    schedule: "16:45 IST",
    queue: "ml_training",
    group: "evening",
    dependsOn: ["worker.download_historical_data"],
  },
  {
    taskName: "worker.auto_backtest",
    label: "Auto Backtest",
    schedule: "17:00 IST",
    queue: "simulation",
    group: "evening",
    dependsOn: ["worker.download_historical_data"],
  },
  {
    taskName: "worker.autopilot_daily",
    label: "AutoPilot",
    schedule: "17:30 IST",
    queue: "simulation",
    group: "evening",
    dependsOn: ["worker.auto_backtest"],
  },
  {
    taskName: "tasks.bhavcopy_tasks.download_bhavcopy",
    label: "Bhavcopy Download",
    schedule: "19:00 IST",
    queue: "data",
    group: "evening",
    dependsOn: [],
  },
  {
    taskName: "worker.train_autonomous_pipeline",
    label: "ML Retrain",
    schedule: "22:30 IST",
    queue: "ml_training",
    group: "evening",
    dependsOn: ["worker.download_historical_data"],
  },
  {
    taskName: "worker.train_hmm_regime",
    label: "HMM Regime Train",
    schedule: "23:30 IST",
    queue: "ml_training",
    group: "evening",
    dependsOn: ["worker.train_autonomous_pipeline"],
  },

  // ── Maintenance ──────────────────────────────────────────
  {
    taskName: "worker.cleanup_old_data",
    label: "Data Cleanup",
    schedule: "03:00 IST",
    queue: "data",
    group: "maintenance",
    dependsOn: [],
  },
  {
    taskName: "worker.retention_cleanup",
    label: "Retention Cleanup",
    schedule: "Sun 02:00 IST",
    queue: "maintenance",
    group: "maintenance",
    dependsOn: [],
  },
];

/**
 * Build a lookup map from task name to definition.
 */
export function getTaskDefinitionMap(): Map<string, TaskDefinition> {
  const map = new Map<string, TaskDefinition>();
  for (const def of TASK_DEFINITIONS) {
    map.set(def.taskName, def);
  }
  return map;
}
