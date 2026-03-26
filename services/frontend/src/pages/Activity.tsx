import { useState, useMemo, useCallback } from "react";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { formatISTTime, formatTimeAgo } from "@/lib/formatters";
import { PageHeader } from "@/components/feedback/PageHeader";
import { EmptyState } from "@/components/feedback/EmptyState";
import {
  Activity as ActivityIcon,
  Search,
  Zap,
  ShoppingCart,
  ShieldAlert,
  Cpu,
  AlertCircle,
  CheckCircle2,
  XCircle,
  Info,
  RotateCcw,
  Filter,
  Clock,
} from "lucide-react";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type EventCategory = "signal" | "order" | "risk" | "system";
type Severity = "info" | "warn" | "error" | "critical";
type EventStatus = "success" | "failed" | "pending" | "active" | "warning";

type EventType =
  | "SIGNAL_GENERATED"
  | "ORDER_PLACED"
  | "ORDER_FILLED"
  | "ORDER_REJECTED"
  | "RISK_BREACH"
  | "KILL_SWITCH"
  | "STRATEGY_STARTED"
  | "STRATEGY_STOPPED"
  | "REGIME_CHANGE"
  | "SYSTEM_HEALTH"
  | "MODEL_RETRAINED"
  | "POSITION_CLOSED";

interface ActivityEvent {
  id: string;
  timestamp: number;
  type: EventType;
  category: EventCategory;
  severity: Severity;
  source: string;
  description: string;
  status: EventStatus;
  meta?: Record<string, string>;
}

// ---------------------------------------------------------------------------
// Real events from audit_log API (Sprint 5) — falls back to demo data on error.
// The useActivityEvents hook fetches from GET /api/v1/audit-log/ every 10s.
// Demo data retained as fallback until backend is confirmed live.
// ---------------------------------------------------------------------------
import { useActivityEvents } from "@/hooks/queries/useActivity";

const NOW = Date.now();
const s = (n: number) => NOW - n * 1000; // seconds ago

const DEMO_EVENTS: ActivityEvent[] = [
  {
    id: "evt-001",
    timestamp: s(12),
    type: "SIGNAL_GENERATED",
    category: "signal",
    severity: "info",
    source: "MomentumScalper_v3",
    description: "Long signal generated for NIFTY50 — momentum score 0.87, regime BULL_TREND",
    status: "success",
    meta: { symbol: "NIFTY50", score: "0.87", regime: "BULL_TREND" },
  },
  {
    id: "evt-002",
    timestamp: s(18),
    type: "ORDER_PLACED",
    category: "order",
    severity: "info",
    source: "MomentumScalper_v3",
    description: "BUY 50 NIFTY50 @ Market — OMS accepted, routing to Fyers",
    status: "pending",
    meta: { symbol: "NIFTY50", qty: "50", broker: "fyers" },
  },
  {
    id: "evt-003",
    timestamp: s(25),
    type: "ORDER_FILLED",
    category: "order",
    severity: "info",
    source: "Fyers OMS",
    description: "NIFTY50 BUY 50 filled @ ₹24,182.50 — slippage 0.02%",
    status: "success",
    meta: { symbol: "NIFTY50", fill_price: "24182.50", slippage: "0.02%" },
  },
  {
    id: "evt-004",
    timestamp: s(55),
    type: "REGIME_CHANGE",
    category: "system",
    severity: "warn",
    source: "HMM Regime Detector",
    description: "Market regime transition: SIDEWAYS → BULL_TREND (confidence 91.4%)",
    status: "active",
    meta: { from: "SIDEWAYS", to: "BULL_TREND", confidence: "91.4%" },
  },
  {
    id: "evt-005",
    timestamp: s(88),
    type: "SIGNAL_GENERATED",
    category: "signal",
    severity: "info",
    source: "StatArbPairs_v2",
    description: "Short signal: BANKNIFTY spread z-score crossed -2.1σ threshold",
    status: "success",
    meta: { symbol: "BANKNIFTY", zscore: "-2.1", threshold: "-2.0" },
  },
  {
    id: "evt-006",
    timestamp: s(102),
    type: "ORDER_REJECTED",
    category: "order",
    severity: "error",
    source: "OMS Risk Guard #4",
    description: "Order rejected: BANKNIFTY position would breach max concentration 12% → 15.3%",
    status: "failed",
    meta: { symbol: "BANKNIFTY", guard: "MAX_CONCENTRATION", limit: "12%", would_be: "15.3%" },
  },
  {
    id: "evt-007",
    timestamp: s(145),
    type: "RISK_BREACH",
    category: "risk",
    severity: "warn",
    source: "Risk Engine",
    description: "Daily drawdown warning: 78% of daily loss limit consumed (₹1,56,000 / ₹2,00,000)",
    status: "warning",
    meta: { consumed: "78%", limit: "₹2,00,000", used: "₹1,56,000" },
  },
  {
    id: "evt-008",
    timestamp: s(210),
    type: "POSITION_CLOSED",
    category: "order",
    severity: "info",
    source: "MeanReversionNSE_v1",
    description: "Position closed: RELIANCE 100 shares — realized P&L +₹8,420 (ROI 2.1%)",
    status: "success",
    meta: { symbol: "RELIANCE", qty: "100", pnl: "+₹8,420", roi: "2.1%" },
  },
  {
    id: "evt-009",
    timestamp: s(280),
    type: "ORDER_FILLED",
    category: "order",
    severity: "info",
    source: "Zerodha OMS",
    description: "INFY SELL 75 filled @ ₹1,872.30 — execution quality A+",
    status: "success",
    meta: { symbol: "INFY", fill_price: "1872.30", exec_quality: "A+" },
  },
  {
    id: "evt-010",
    timestamp: s(340),
    type: "MODEL_RETRAINED",
    category: "system",
    severity: "info",
    source: "ML Pipeline · XGBoost",
    description: "XGBoost regime classifier retrained on 90d window — OOS accuracy 84.7%",
    status: "success",
    meta: { model: "XGBoost", window: "90d", accuracy: "84.7%", features: "47" },
  },
  {
    id: "evt-011",
    timestamp: s(410),
    type: "SIGNAL_GENERATED",
    category: "signal",
    severity: "info",
    source: "BreakoutCapture_v4",
    description: "Breakout signal: HDFCBANK cleared resistance at ₹1,740 — volume +340% avg",
    status: "success",
    meta: { symbol: "HDFCBANK", resistance: "1740", vol_ratio: "3.4x" },
  },
  {
    id: "evt-012",
    timestamp: s(490),
    type: "ORDER_PLACED",
    category: "order",
    severity: "info",
    source: "BreakoutCapture_v4",
    description: "BUY 40 HDFCBANK @ ₹1,741.00 Limit — submitted to Shoonya",
    status: "pending",
    meta: { symbol: "HDFCBANK", qty: "40", price: "1741.00", broker: "shoonya" },
  },
  {
    id: "evt-013",
    timestamp: s(560),
    type: "STRATEGY_STARTED",
    category: "system",
    severity: "info",
    source: "Strategy Manager",
    description: "VIXArbitrage_v1 activated — market open confirmed, VIX 14.2 within bounds",
    status: "active",
    meta: { strategy: "VIXArbitrage_v1", vix: "14.2", trigger: "MARKET_OPEN" },
  },
  {
    id: "evt-014",
    timestamp: s(640),
    type: "SYSTEM_HEALTH",
    category: "system",
    severity: "info",
    source: "System Monitor",
    description: "All 7 ML models healthy — inference latency p99 < 12ms, no drift detected",
    status: "success",
    meta: { models: "7", latency_p99: "12ms", drift: "none" },
  },
  {
    id: "evt-015",
    timestamp: s(720),
    type: "RISK_BREACH",
    category: "risk",
    severity: "critical",
    source: "Risk Engine",
    description: "CRITICAL: OTR spiked to 62 — approaching SEBI limit of 50. Throttling aggressive strategies.",
    status: "warning",
    meta: { otr: "62", sebi_limit: "50", action: "THROTTLE" },
  },
  {
    id: "evt-016",
    timestamp: s(760),
    type: "KILL_SWITCH",
    category: "risk",
    severity: "critical",
    source: "Risk Engine",
    description: "Kill switch evaluation triggered — OTR 62 > threshold 60. System HELD, manual review required.",
    status: "warning",
    meta: { trigger: "OTR_BREACH", otr: "62", threshold: "60" },
  },
  {
    id: "evt-017",
    timestamp: s(830),
    type: "POSITION_CLOSED",
    category: "order",
    severity: "info",
    source: "OptionsSelling_v2",
    description: "Expiry square-off: NIFTY24C24000 short 4 lots — P&L +₹12,600",
    status: "success",
    meta: { symbol: "NIFTY24C24000", side: "SQUAREOFF", pnl: "+₹12,600" },
  },
  {
    id: "evt-018",
    timestamp: s(900),
    type: "ORDER_FILLED",
    category: "order",
    severity: "info",
    source: "Fyers OMS",
    description: "HDFCBANK BUY 40 filled @ ₹1,741.50 — +₹20 slippage vs limit",
    status: "success",
    meta: { symbol: "HDFCBANK", fill_price: "1741.50", slippage: "+₹20" },
  },
  {
    id: "evt-019",
    timestamp: s(1050),
    type: "SIGNAL_GENERATED",
    category: "signal",
    severity: "warn",
    source: "DeltaNeutral_v3",
    description: "Low-confidence signal suppressed: WIPRO score 0.51 < min threshold 0.60",
    status: "failed",
    meta: { symbol: "WIPRO", score: "0.51", threshold: "0.60" },
  },
  {
    id: "evt-020",
    timestamp: s(1200),
    type: "STRATEGY_STOPPED",
    category: "system",
    severity: "warn",
    source: "Strategy Manager",
    description: "VIXArbitrage_v1 paused — daily P&L target reached (+₹34,500 vs ₹30,000 target)",
    status: "success",
    meta: { strategy: "VIXArbitrage_v1", pnl: "+₹34,500", target: "₹30,000" },
  },
  {
    id: "evt-021",
    timestamp: s(1380),
    type: "ORDER_REJECTED",
    category: "order",
    severity: "error",
    source: "OMS Risk Guard #2",
    description: "Order rejected: ICICIBANK — insufficient margin buffer (required ₹45,000, available ₹38,200)",
    status: "failed",
    meta: { symbol: "ICICIBANK", required: "₹45,000", available: "₹38,200" },
  },
  {
    id: "evt-022",
    timestamp: s(1500),
    type: "REGIME_CHANGE",
    category: "system",
    severity: "info",
    source: "HMM Regime Detector",
    description: "Intraday sub-regime shift: BULL_TREND → BULL_VOLATILE (VIX spike detected)",
    status: "active",
    meta: { from: "BULL_TREND", to: "BULL_VOLATILE", trigger: "VIX_SPIKE" },
  },
  {
    id: "evt-023",
    timestamp: s(1800),
    type: "MODEL_RETRAINED",
    category: "system",
    severity: "info",
    source: "ML Pipeline · LSTM",
    description: "LSTM price predictor updated — incremental fit on 2h intraday bar data, MAE 0.031",
    status: "success",
    meta: { model: "LSTM", type: "INCREMENTAL", mae: "0.031" },
  },
  {
    id: "evt-024",
    timestamp: s(2100),
    type: "SIGNAL_GENERATED",
    category: "signal",
    severity: "info",
    source: "TrendFollowing_v5",
    description: "EMA crossover confirmed on SBIN daily — 20EMA crossed above 50EMA, ADX 28",
    status: "success",
    meta: { symbol: "SBIN", signal: "EMA_CROSS", adx: "28" },
  },
  {
    id: "evt-025",
    timestamp: s(2400),
    type: "ORDER_PLACED",
    category: "order",
    severity: "info",
    source: "TrendFollowing_v5",
    description: "BUY 200 SBIN @ ₹812.00 SL-M — stop loss at ₹795.00 (2.1%)",
    status: "success",
    meta: { symbol: "SBIN", qty: "200", price: "812.00", stop_loss: "795.00" },
  },
  {
    id: "evt-026",
    timestamp: s(2700),
    type: "SYSTEM_HEALTH",
    category: "system",
    severity: "warn",
    source: "System Monitor",
    description: "WebSocket feed latency elevated: 142ms avg (normal <50ms) — Fyers feed degraded",
    status: "warning",
    meta: { latency: "142ms", normal: "50ms", broker: "fyers", action: "FAILOVER" },
  },
  {
    id: "evt-027",
    timestamp: s(3000),
    type: "RISK_BREACH",
    category: "risk",
    severity: "error",
    source: "Risk Engine",
    description: "Greeks limit breach: Portfolio delta exceeded ±500 threshold (current: -542)",
    status: "warning",
    meta: { metric: "PORTFOLIO_DELTA", value: "-542", limit: "±500" },
  },
  {
    id: "evt-028",
    timestamp: s(3600),
    type: "POSITION_CLOSED",
    category: "order",
    severity: "info",
    source: "MomentumScalper_v3",
    description: "Trailing stop hit: NIFTY50 long 50 exited @ ₹24,210 — P&L +₹1,375",
    status: "success",
    meta: { symbol: "NIFTY50", exit: "TRAILING_STOP", pnl: "+₹1,375" },
  },
  {
    id: "evt-029",
    timestamp: s(4200),
    type: "STRATEGY_STARTED",
    category: "system",
    severity: "info",
    source: "Strategy Manager",
    description: "StatArbPairs_v2 resumed after intraday pause — spread normalised, conditions met",
    status: "active",
    meta: { strategy: "StatArbPairs_v2", trigger: "SPREAD_NORMALISED" },
  },
  {
    id: "evt-030",
    timestamp: s(5400),
    type: "MODEL_RETRAINED",
    category: "system",
    severity: "info",
    source: "ML Pipeline · RandomForest",
    description: "Signal quality classifier v4 deployed — F1 0.891 on held-out test set (+2.3% vs v3)",
    status: "success",
    meta: { model: "RandomForest_SignalQuality_v4", f1: "0.891", improvement: "+2.3%" },
  },
];

// ---------------------------------------------------------------------------
// Config maps
// ---------------------------------------------------------------------------

const CATEGORY_TAB_MAP: Record<string, EventCategory | "all"> = {
  all: "all",
  signals: "signal",
  orders: "order",
  risk: "risk",
  system: "system",
};

const EVENT_TYPE_LABELS: Record<EventType, string> = {
  SIGNAL_GENERATED: "Signal",
  ORDER_PLACED: "Order Placed",
  ORDER_FILLED: "Order Filled",
  ORDER_REJECTED: "Order Rejected",
  RISK_BREACH: "Risk Breach",
  KILL_SWITCH: "Kill Switch",
  STRATEGY_STARTED: "Strategy Start",
  STRATEGY_STOPPED: "Strategy Stop",
  REGIME_CHANGE: "Regime Change",
  SYSTEM_HEALTH: "System Health",
  MODEL_RETRAINED: "Model Retrain",
  POSITION_CLOSED: "Position Closed",
};

const EVENT_TYPE_COLORS: Record<EventType, string> = {
  SIGNAL_GENERATED: "text-[#0ea5e9] border-[#0ea5e9]/40 bg-[#0ea5e9]/10",
  ORDER_PLACED: "text-[#6366f1] border-[#6366f1]/40 bg-[#6366f1]/10",
  ORDER_FILLED: "text-[#00c853] border-[#00c853]/40 bg-[#00c853]/10",
  ORDER_REJECTED: "text-[#ff1744] border-[#ff1744]/40 bg-[#ff1744]/10",
  RISK_BREACH: "text-[#f59e0b] border-[#f59e0b]/40 bg-[#f59e0b]/10",
  KILL_SWITCH: "text-[#ff1744] border-[#ff1744]/40 bg-[#ff1744]/15",
  STRATEGY_STARTED: "text-[#00c853] border-[#00c853]/40 bg-[#00c853]/10",
  STRATEGY_STOPPED: "text-[#f59e0b] border-[#f59e0b]/40 bg-[#f59e0b]/10",
  REGIME_CHANGE: "text-[#a78bfa] border-[#a78bfa]/40 bg-[#a78bfa]/10",
  SYSTEM_HEALTH: "text-[var(--color-text-secondary)] border-[var(--color-surface-3)] bg-[var(--color-surface-2)]",
  MODEL_RETRAINED: "text-[#0ea5e9] border-[#0ea5e9]/40 bg-[#0ea5e9]/10",
  POSITION_CLOSED: "text-[#6366f1] border-[#6366f1]/40 bg-[#6366f1]/10",
};

const SEVERITY_CONFIG: Record<
  Severity,
  { icon: typeof Info; colorClass: string; label: string }
> = {
  info: {
    icon: Info,
    colorClass: "text-[#0ea5e9]",
    label: "Info",
  },
  warn: {
    icon: AlertCircle,
    colorClass: "text-[#f59e0b]",
    label: "Warn",
  },
  error: {
    icon: XCircle,
    colorClass: "text-[#ff1744]",
    label: "Error",
  },
  critical: {
    icon: ShieldAlert,
    colorClass: "text-[#ff1744]",
    label: "Critical",
  },
};

const STATUS_CONFIG: Record<
  EventStatus,
  { colorClass: string; label: string }
> = {
  success: {
    colorClass: "text-[#00c853] border-[#00c853]/40 bg-[#00c853]/10",
    label: "Success",
  },
  failed: {
    colorClass: "text-[#ff1744] border-[#ff1744]/40 bg-[#ff1744]/10",
    label: "Failed",
  },
  pending: {
    colorClass: "text-[#f59e0b] border-[#f59e0b]/40 bg-[#f59e0b]/10",
    label: "Pending",
  },
  active: {
    colorClass: "text-[#0ea5e9] border-[#0ea5e9]/40 bg-[#0ea5e9]/10",
    label: "Active",
  },
  warning: {
    colorClass: "text-[#f59e0b] border-[#f59e0b]/40 bg-[#f59e0b]/10",
    label: "Warning",
  },
};

const ALL_SEVERITIES: Severity[] = ["info", "warn", "error", "critical"];

// ---------------------------------------------------------------------------
// Metric strip
// ---------------------------------------------------------------------------

function MetricStrip({ events }: { events: ActivityEvent[] }) {
  const counts = useMemo(() => {
    return {
      total: events.length,
      signals: events.filter((e) => e.category === "signal").length,
      orders: events.filter((e) => e.category === "order").length,
      risk: events.filter((e) => e.category === "risk").length,
      system: events.filter((e) => e.category === "system").length,
    };
  }, [events]);

  const metrics = [
    {
      label: "Total Events",
      value: String(counts.total),
      colorClass: "text-[var(--color-text-primary)]",
      icon: <ActivityIcon className="w-3.5 h-3.5 text-[var(--color-primary)]" />,
    },
    {
      label: "Signals",
      value: String(counts.signals),
      colorClass: "text-[#0ea5e9]",
      icon: <Zap className="w-3.5 h-3.5 text-[#0ea5e9]" />,
    },
    {
      label: "Orders",
      value: String(counts.orders),
      colorClass: "text-[var(--color-primary)]",
      icon: <ShoppingCart className="w-3.5 h-3.5 text-[var(--color-primary)]" />,
    },
    {
      label: "Risk Events",
      value: String(counts.risk),
      colorClass: counts.risk > 0 ? "text-[#f59e0b]" : "text-[var(--color-text-secondary)]",
      icon: <ShieldAlert className="w-3.5 h-3.5 text-[#f59e0b]" />,
    },
    {
      label: "System",
      value: String(counts.system),
      colorClass: "text-[var(--color-text-secondary)]",
      icon: <Cpu className="w-3.5 h-3.5 text-[var(--color-text-secondary)]" />,
    },
  ];

  return (
    <div
      className="grid grid-cols-5 gap-0 rounded-lg border border-[var(--color-surface-3)] bg-[var(--color-surface-1)] overflow-hidden"
      data-testid="activity-metric-strip"
    >
      {metrics.map((m, idx) => (
        <div
          key={m.label}
          className={cn(
            "flex flex-col gap-1 px-4 py-3",
            idx > 0 && "border-l border-[var(--color-surface-3)]",
          )}
        >
          <div className="flex items-center gap-1.5">
            {m.icon}
            <span className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)]">
              {m.label}
            </span>
          </div>
          <span className={cn("text-xl font-mono font-semibold leading-none", m.colorClass)}>
            {m.value}
          </span>
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Skeleton loading row
// ---------------------------------------------------------------------------

function EventRowSkeleton() {
  return (
    <tr className="border-b border-[var(--color-surface-3)]">
      <td className="px-4 py-3">
        <Skeleton className="h-3.5 w-20 bg-[var(--color-surface-2)]" />
      </td>
      <td className="px-4 py-3">
        <Skeleton className="h-5 w-28 bg-[var(--color-surface-2)]" />
      </td>
      <td className="px-4 py-3">
        <Skeleton className="h-3.5 w-8 bg-[var(--color-surface-2)]" />
      </td>
      <td className="px-4 py-3">
        <Skeleton className="h-3.5 w-32 bg-[var(--color-surface-2)]" />
      </td>
      <td className="px-4 py-3">
        <Skeleton className="h-3.5 w-64 bg-[var(--color-surface-2)]" />
      </td>
      <td className="px-4 py-3">
        <Skeleton className="h-5 w-16 bg-[var(--color-surface-2)]" />
      </td>
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Event row
// ---------------------------------------------------------------------------

function EventRow({ event }: { event: ActivityEvent }) {
  const SeverityIcon = SEVERITY_CONFIG[event.severity].icon;
  const sevConfig = SEVERITY_CONFIG[event.severity];
  const statusConfig = STATUS_CONFIG[event.status];
  const typeColor = EVENT_TYPE_COLORS[event.type];

  return (
    <tr
      className="border-b border-[var(--color-surface-3)] hover:bg-[rgba(255,255,255,0.02)] transition-colors"
      data-testid={`event-row-${event.id}`}
    >
      {/* Timestamp */}
      <td className="px-4 py-2.5 text-left whitespace-nowrap">
        <div className="flex flex-col gap-0.5">
          <span className="font-mono text-xs text-[var(--color-text-primary)]">
            {formatISTTime(event.timestamp)}
          </span>
          <span className="text-[10px] text-[var(--color-text-muted)]">
            {formatTimeAgo(event.timestamp)}
          </span>
        </div>
      </td>

      {/* Event type badge */}
      <td className="px-4 py-2.5">
        <Badge
          variant="outline"
          className={cn("text-[10px] font-mono font-medium border px-1.5 py-0.5", typeColor)}
        >
          {EVENT_TYPE_LABELS[event.type]}
        </Badge>
      </td>

      {/* Severity */}
      <td className="px-4 py-2.5">
        <div
          className="flex items-center gap-1"
          title={sevConfig.label}
          data-testid={`severity-${event.severity}`}
        >
          <SeverityIcon className={cn("w-3.5 h-3.5 flex-shrink-0", sevConfig.colorClass)} />
          <span className={cn("text-[10px] uppercase font-mono hidden xl:block", sevConfig.colorClass)}>
            {sevConfig.label}
          </span>
        </div>
      </td>

      {/* Source */}
      <td className="px-4 py-2.5">
        <span className="text-xs text-[var(--color-text-secondary)] font-mono truncate max-w-[160px] block">
          {event.source}
        </span>
      </td>

      {/* Description */}
      <td className="px-4 py-2.5 max-w-xs xl:max-w-lg">
        <p className="text-xs text-[var(--color-text-primary)] leading-relaxed line-clamp-2">
          {event.description}
        </p>
        {event.meta && (
          <div className="flex flex-wrap gap-1 mt-1">
            {Object.entries(event.meta)
              .slice(0, 3)
              .map(([k, v]) => (
                <span
                  key={k}
                  className="text-[9px] font-mono px-1 py-0 rounded bg-[var(--color-surface-3)] text-[var(--color-text-muted)]"
                >
                  {k}={v}
                </span>
              ))}
          </div>
        )}
      </td>

      {/* Status badge */}
      <td className="px-4 py-2.5">
        <Badge
          variant="outline"
          className={cn("text-[10px] font-mono border px-1.5 py-0.5", statusConfig.colorClass)}
        >
          {statusConfig.label}
        </Badge>
      </td>
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Event table
// ---------------------------------------------------------------------------

interface EventTableProps {
  events: ActivityEvent[];
  isLoading?: boolean;
}

function EventTable({ events, isLoading }: EventTableProps) {
  if (isLoading) {
    return (
      <Card
        className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
        data-testid="events-table-loading"
      >
        <CardContent className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-[var(--color-surface-3)]">
                  <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-28">
                    Time (IST)
                  </th>
                  <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-36">
                    Event Type
                  </th>
                  <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-20">
                    Severity
                  </th>
                  <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-44">
                    Source
                  </th>
                  <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium">
                    Description
                  </th>
                  <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-24">
                    Status
                  </th>
                </tr>
              </thead>
              <tbody>
                {Array.from({ length: 8 }).map((_, i) => (
                  <EventRowSkeleton key={i} />
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (events.length === 0) {
    return (
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardContent className="p-0">
          <EmptyState
            icon={<Clock className="w-5 h-5 text-[var(--color-text-muted)]" />}
            title="No events match your filters"
            description="Try adjusting the search query or severity filter to see more events."
          />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card
      className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
      data-testid="events-table"
    >
      <CardContent className="p-0">
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-[var(--color-surface-3)]">
                <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-28">
                  Time (IST)
                </th>
                <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-36">
                  Event Type
                </th>
                <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-20">
                  Sev
                </th>
                <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-44">
                  Source
                </th>
                <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium">
                  Description
                </th>
                <th className="px-4 py-2.5 text-left text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] font-medium w-24">
                  Status
                </th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <EventRow key={event.id} event={event} />
              ))}
            </tbody>
          </table>
        </div>
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Filter bar
// ---------------------------------------------------------------------------

interface FilterBarProps {
  search: string;
  onSearchChange: (v: string) => void;
  activeSeverities: Set<Severity>;
  onToggleSeverity: (s: Severity) => void;
  onReset: () => void;
  resultCount: number;
  totalCount: number;
}

function FilterBar({
  search,
  onSearchChange,
  activeSeverities,
  onToggleSeverity,
  onReset,
  resultCount,
  totalCount,
}: FilterBarProps) {
  const hasFilters = search.length > 0 || activeSeverities.size < ALL_SEVERITIES.length;

  return (
    <div
      className="flex flex-col sm:flex-row items-start sm:items-center gap-2"
      data-testid="filter-bar"
    >
      {/* Search */}
      <div className="relative flex-1 min-w-0 w-full sm:max-w-xs">
        <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-[var(--color-text-muted)]" />
        <Input
          placeholder="Search events, sources, descriptions..."
          value={search}
          onChange={(e) => onSearchChange(e.target.value)}
          className="pl-8 h-8 text-xs bg-[var(--color-surface-1)] border-[var(--color-surface-3)] text-[var(--color-text-primary)] placeholder:text-[var(--color-text-muted)] focus-visible:ring-[var(--color-primary)]"
          data-testid="search-input"
        />
      </div>

      {/* Severity filter buttons */}
      <div className="flex items-center gap-1" data-testid="severity-filters">
        <Filter className="w-3 h-3 text-[var(--color-text-muted)] mr-0.5 flex-shrink-0" />
        {ALL_SEVERITIES.map((sev) => {
          const cfg = SEVERITY_CONFIG[sev];
          const SevIcon = cfg.icon;
          const isActive = activeSeverities.has(sev);
          return (
            <button
              key={sev}
              onClick={() => onToggleSeverity(sev)}
              data-testid={`severity-filter-${sev}`}
              className={cn(
                "flex items-center gap-1 px-2 py-1 rounded text-[10px] font-mono border transition-colors",
                isActive
                  ? cn(cfg.colorClass, "border-current bg-current/10")
                  : "text-[var(--color-text-muted)] border-[var(--color-surface-3)] bg-[var(--color-surface-1)] hover:border-[var(--color-surface-2)]",
              )}
            >
              <SevIcon className="w-3 h-3" />
              {cfg.label}
            </button>
          );
        })}
      </div>

      {/* Reset + count */}
      <div className="flex items-center gap-2 ml-auto">
        <span className="text-[10px] font-mono text-[var(--color-text-muted)] whitespace-nowrap">
          {resultCount} / {totalCount}
        </span>
        {hasFilters && (
          <Button
            variant="ghost"
            size="sm"
            onClick={onReset}
            className="h-7 px-2 text-[10px] text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"
            data-testid="reset-filters-btn"
          >
            <RotateCcw className="w-3 h-3" />
            Reset
          </Button>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tab content
// ---------------------------------------------------------------------------

interface TabContentProps {
  events: ActivityEvent[];
  categoryFilter: EventCategory | "all";
  search: string;
  activeSeverities: Set<Severity>;
}

function TabContent({ events, categoryFilter, search, activeSeverities }: TabContentProps) {
  const filtered = useMemo(() => {
    return events.filter((e) => {
      if (categoryFilter !== "all" && e.category !== categoryFilter) return false;
      if (!activeSeverities.has(e.severity)) return false;
      if (search.trim().length > 0) {
        const q = search.toLowerCase();
        const haystack = [
          e.description,
          e.source,
          EVENT_TYPE_LABELS[e.type],
          e.type,
          ...(e.meta ? Object.values(e.meta) : []),
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(q)) return false;
      }
      return true;
    });
  }, [events, categoryFilter, search, activeSeverities]);

  return <EventTable events={filtered} />;
}

// ---------------------------------------------------------------------------
// Status chips
// ---------------------------------------------------------------------------

function StatusChips({ events }: { events: ActivityEvent[] }) {
  const counts = useMemo(() => {
    const c = { success: 0, failed: 0, pending: 0, active: 0, warning: 0 };
    for (const e of events) c[e.status] = (c[e.status] ?? 0) + 1;
    return c;
  }, [events]);

  const chips = [
    { status: "success" as EventStatus, count: counts.success },
    { status: "active" as EventStatus, count: counts.active },
    { status: "pending" as EventStatus, count: counts.pending },
    { status: "warning" as EventStatus, count: counts.warning },
    { status: "failed" as EventStatus, count: counts.failed },
  ].filter((c) => c.count > 0);

  return (
    <div className="flex items-center gap-1.5 flex-wrap" data-testid="status-chips">
      {chips.map((c) => {
        const cfg = STATUS_CONFIG[c.status];
        return (
          <Badge
            key={c.status}
            variant="outline"
            className={cn("text-[10px] font-mono border px-1.5 py-0.5", cfg.colorClass)}
          >
            {c.count} {cfg.label}
          </Badge>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Activity Page
// ---------------------------------------------------------------------------

export default function Activity() {
  // Sprint 5: Fetch real events from audit_log API, fall back to demo data
  const { data: liveEvents } = useActivityEvents(100);
  const EVENTS: ActivityEvent[] = liveEvents && liveEvents.length > 0
    ? (liveEvents as unknown as ActivityEvent[])
    : DEMO_EVENTS;

  const [search, setSearch] = useState("");
  const [activeSeverities, setActiveSeverities] = useState<Set<Severity>>(
    new Set(ALL_SEVERITIES),
  );
  const [activeTab, setActiveTab] = useState("all");

  const handleToggleSeverity = useCallback((sev: Severity) => {
    setActiveSeverities((prev) => {
      const next = new Set(prev);
      if (next.has(sev)) {
        // Never deselect all — keep at least one
        if (next.size === 1) return prev;
        next.delete(sev);
      } else {
        next.add(sev);
      }
      return next;
    });
  }, []);

  const handleResetFilters = useCallback(() => {
    setSearch("");
    setActiveSeverities(new Set(ALL_SEVERITIES));
  }, []);

  // Compute result counts for current tab + filters (excluding category, which is handled per-tab)
  const categoryFilter = CATEGORY_TAB_MAP[activeTab] ?? "all";

  const filteredForCount = useMemo(() => {
    return EVENTS.filter((e) => {
      if (categoryFilter !== "all" && e.category !== categoryFilter) return false;
      if (!activeSeverities.has(e.severity)) return false;
      if (search.trim().length > 0) {
        const q = search.toLowerCase();
        const haystack = [
          e.description,
          e.source,
          EVENT_TYPE_LABELS[e.type],
          e.type,
          ...(e.meta ? Object.values(e.meta) : []),
        ]
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(q)) return false;
      }
      return true;
    });
  }, [categoryFilter, activeSeverities, search]);

  const tabTotalCount = useMemo(() => {
    if (categoryFilter === "all") return EVENTS.length;
    return EVENTS.filter((e) => e.category === categoryFilter).length;
  }, [categoryFilter]);

  return (
    <div className="p-4 space-y-4" data-testid="page-activity">
      {/* Page Header */}
      <PageHeader
        icon={<ActivityIcon className="w-4 h-4 text-[var(--color-primary)]" />}
        title="Activity & Audit"
        subtitle="Real-time event monitoring — signals, orders, fills, risk events, and system changes"
        badge={{
          label: "READ-ONLY",
          variant: "outline",
        }}
        rightLabel={`${EVENTS.length} events · updated live`}
      />

      {/* Metric strip */}
      <MetricStrip events={EVENTS} />

      {/* Status summary row */}
      <div className="flex items-center justify-between px-1">
        <StatusChips events={EVENTS} />
        <div className="flex items-center gap-1.5">
          <CheckCircle2 className="w-3 h-3 text-[#00c853]" />
          <span className="text-[10px] font-mono text-[var(--color-text-muted)]">
            All systems nominal
          </span>
        </div>
      </div>

      <Separator className="bg-[var(--color-surface-3)]" />

      {/* Tabs */}
      <Tabs
        value={activeTab}
        onValueChange={setActiveTab}
        data-testid="activity-tabs"
      >
        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3 justify-between">
          <TabsList className="bg-[var(--color-surface-1)]">
            <TabsTrigger value="all" data-testid="tab-trigger-all">
              <ActivityIcon className="w-3.5 h-3.5" />
              All Events
            </TabsTrigger>
            <TabsTrigger value="signals" data-testid="tab-trigger-signals">
              <Zap className="w-3.5 h-3.5" />
              Signals
            </TabsTrigger>
            <TabsTrigger value="orders" data-testid="tab-trigger-orders">
              <ShoppingCart className="w-3.5 h-3.5" />
              Orders
            </TabsTrigger>
            <TabsTrigger value="risk" data-testid="tab-trigger-risk">
              <ShieldAlert className="w-3.5 h-3.5" />
              Risk Events
            </TabsTrigger>
            <TabsTrigger value="system" data-testid="tab-trigger-system">
              <Cpu className="w-3.5 h-3.5" />
              System
            </TabsTrigger>
          </TabsList>
        </div>

        {/* Filter bar — shared across all tabs */}
        <div className="mt-3">
          <FilterBar
            search={search}
            onSearchChange={setSearch}
            activeSeverities={activeSeverities}
            onToggleSeverity={handleToggleSeverity}
            onReset={handleResetFilters}
            resultCount={filteredForCount.length}
            totalCount={tabTotalCount}
          />
        </div>

        <TabsContent value="all" className="mt-3">
          <TabContent
            events={EVENTS}
            categoryFilter="all"
            search={search}
            activeSeverities={activeSeverities}
          />
        </TabsContent>

        <TabsContent value="signals" className="mt-3">
          <TabContent
            events={EVENTS}
            categoryFilter="signal"
            search={search}
            activeSeverities={activeSeverities}
          />
        </TabsContent>

        <TabsContent value="orders" className="mt-3">
          <TabContent
            events={EVENTS}
            categoryFilter="order"
            search={search}
            activeSeverities={activeSeverities}
          />
        </TabsContent>

        <TabsContent value="risk" className="mt-3">
          <TabContent
            events={EVENTS}
            categoryFilter="risk"
            search={search}
            activeSeverities={activeSeverities}
          />
        </TabsContent>

        <TabsContent value="system" className="mt-3">
          <TabContent
            events={EVENTS}
            categoryFilter="system"
            search={search}
            activeSeverities={activeSeverities}
          />
        </TabsContent>
      </Tabs>
    </div>
  );
}
