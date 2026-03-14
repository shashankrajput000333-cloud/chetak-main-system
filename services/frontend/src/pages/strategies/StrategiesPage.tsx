import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { strategiesApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Activity, ChevronDown, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import { useStrategyNav } from "@/hooks/useStrategyNav";

// ---------------------------------------------------------------------------
// Strategy Type Grouping (Enhancement E2)
// ---------------------------------------------------------------------------

const STRATEGY_GROUPS: { label: string; key: string; types: string[] }[] = [
  {
    label: "MOMENTUM",
    key: "momentum",
    types: [
      "ema_crossover", "rsi_adx_trend", "macd_momentum", "vwap_momentum",
      "chartink_momentum", "momentum_intraday", "opening_range_breakout",
      "volume_breakout", "momentum",
    ],
  },
  {
    label: "TREND",
    key: "trend",
    types: ["supertrend_follow", "mtf_confluence", "gap_and_go", "pivot_bounce", "trend"],
  },
  {
    label: "MEAN-REVERSION",
    key: "mean_reversion",
    types: ["mean_reversion", "vwap_reversion", "bollinger_breakout", "obv_divergence"],
  },
  {
    label: "VOLATILITY",
    key: "volatility",
    types: ["stochastic_scalper", "volatility"],
  },
  {
    label: "ML",
    key: "ml",
    types: ["ml_signal"],
  },
  {
    label: "PAIRS",
    key: "pairs",
    types: ["pair_trading"],
  },
  {
    label: "OPTIONS",
    key: "options",
    types: ["covered_call", "bull_call_spread", "iron_condor", "straddle", "options"],
  },
];

function groupStrategies(strategies: Strategy[]): { label: string; key: string; items: Strategy[] }[] {
  const groups: { label: string; key: string; items: Strategy[] }[] = [];
  const placed = new Set<string>();

  for (const group of STRATEGY_GROUPS) {
    const items = strategies.filter((s) => {
      const t = (s.type ?? s.strategy_type ?? "").toLowerCase();
      return group.types.some((gt) => t.includes(gt));
    });
    if (items.length > 0) {
      items.forEach((s) => placed.add(s.id));
      groups.push({ label: group.label, key: group.key, items });
    }
  }

  const remaining = strategies.filter((s) => !placed.has(s.id));
  if (remaining.length > 0) {
    groups.push({ label: "OTHER", key: "other", items: remaining });
  }

  return groups;
}

// ---------------------------------------------------------------------------
// Format strategy name from snake_case to Title Case
// ---------------------------------------------------------------------------

function formatStrategyName(name: string): string {
  return name
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

// ---------------------------------------------------------------------------
// Strategy Card
// ---------------------------------------------------------------------------

const statusDotColor: Record<string, string> = {
  active: "bg-emerald-500",
  warming: "bg-amber-500",
  paused: "bg-muted-foreground",
  halted: "bg-destructive",
  stopped: "bg-muted-foreground",
  inactive: "bg-muted-foreground",
};

function StrategyCard({
  strategy,
  onClick,
  selected,
}: {
  strategy: Strategy;
  onClick: () => void;
  selected?: boolean;
}) {
  const isEnabled = strategy.enabled;
  const status = strategy.status ?? (isEnabled ? "active" : "stopped");
  const pnl = (strategy.parameters as Record<string, unknown>)?.["pnl"] as number | undefined;

  return (
    <Card
      className={cn(
        "cursor-pointer transition-all duration-200",
        "hover:border-primary/30 hover:shadow-md hover:shadow-primary/5",
        selected && "ring-2 ring-primary bg-primary/5",
      )}
      onClick={onClick}
    >
      <CardContent className="p-4 space-y-3">
        {/* Row 1: Status dot + Name */}
        <div className="flex items-start gap-2.5">
          <div
            className={cn(
              "mt-1.5 h-2 w-2 rounded-full shrink-0",
              isEnabled
                ? (statusDotColor[status] ?? statusDotColor.stopped)
                : "bg-muted-foreground",
            )}
          />
          <div className="min-w-0 flex-1">
            <h3 className="text-sm font-semibold truncate leading-tight">
              {formatStrategyName(strategy.name)}
            </h3>
            <p className="text-[11px] text-muted-foreground capitalize mt-0.5">
              {(strategy.type ?? strategy.strategy_type ?? "\u2014").replace(/_/g, " ")}
            </p>
          </div>
        </div>

        {/* Row 2: P&L + Enabled badge */}
        <div className="flex items-center justify-between">
          <span
            className={cn(
              "font-mono-price text-sm font-bold",
              pnl != null && pnl > 0 && "text-profit",
              pnl != null && pnl < 0 && "text-loss",
              (pnl == null || pnl === 0) && "text-muted-foreground",
            )}
          >
            {pnl != null ? `${pnl >= 0 ? "+" : ""}${formatINR(pnl)}` : "\u20b90"}
          </span>
          <Badge
            variant="outline"
            className={cn(
              "text-[10px] px-2 py-0",
              isEnabled
                ? "text-emerald-500 border-emerald-500/30 bg-emerald-500/5"
                : "text-muted-foreground border-muted-foreground/30",
            )}
          >
            {isEnabled ? "Enabled" : "Disabled"}
          </Badge>
        </div>
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Collapsible Group
// ---------------------------------------------------------------------------

function StrategyGroup({
  label,
  items,
  selectedId,
  onCardClick,
  defaultOpen = true,
}: {
  label: string;
  items: Strategy[];
  selectedId: string | null;
  onCardClick: (id: string) => void;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);

  const groupPnl = items.reduce((sum, s) => {
    const p = (s.parameters as Record<string, unknown>)?.["pnl"] as number | undefined;
    return sum + (p ?? 0);
  }, 0);

  const enabledCount = items.filter((s) => s.enabled).length;

  return (
    <div>
      {/* Group header (clickable to collapse) */}
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="flex items-center justify-between w-full mb-2.5 group"
      >
        <div className="flex items-center gap-2">
          {open ? (
            <ChevronDown className="h-3.5 w-3.5 text-muted-foreground" />
          ) : (
            <ChevronRight className="h-3.5 w-3.5 text-muted-foreground" />
          )}
          <h2 className="text-xs font-bold text-muted-foreground uppercase tracking-widest">
            {label}
          </h2>
          <span className="text-[11px] text-muted-foreground/70 font-mono-price">
            ({enabledCount}/{items.length})
          </span>
        </div>
        {groupPnl !== 0 && (
          <span
            className={cn(
              "font-mono-price text-xs font-semibold",
              groupPnl >= 0 ? "text-profit" : "text-loss",
            )}
          >
            {groupPnl >= 0 ? "+" : ""}
            {formatINR(groupPnl)}
          </span>
        )}
      </button>

      {/* Cards grid */}
      {open && (
        <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-4">
          {items.map((s) => (
            <StrategyCard
              key={s.id}
              strategy={s}
              selected={s.id === selectedId}
              onClick={() => onCardClick(s.id)}
            />
          ))}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------

export default function StrategiesPage() {
  const navigate = useNavigate();

  const { data: strategiesRes, isLoading } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
    staleTime: 15_000,
    refetchInterval: 15_000,
  });

  const strategies: Strategy[] = strategiesRes?.data ?? [];
  const groups = groupStrategies(strategies);
  const { selectedId } = useStrategyNav(strategies.map((s) => s.id));
  const activeCount = strategies.filter((s) => s.enabled || s.status === "active").length;

  return (
    <div className="space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Strategy Monitor</h1>
          <p className="text-sm text-muted-foreground mt-0.5">
            <span className="font-mono-price font-semibold">{strategies.length}</span> strategies
            {" \u00b7 "}
            <span className="font-mono-price font-semibold text-profit">{activeCount}</span> active
          </p>
        </div>
      </div>

      {/* Loading */}
      {isLoading ? (
        <div className="grid grid-cols-2 gap-2.5 md:grid-cols-3 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-lg" />
          ))}
        </div>
      ) : strategies.length === 0 ? (
        /* Empty state */
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12">
            <Activity className="mb-3 h-10 w-10 text-muted-foreground opacity-40" />
            <p className="text-muted-foreground">No strategies loaded</p>
          </CardContent>
        </Card>
      ) : (
        /* Strategy groups */
        <div className="space-y-6">
          {groups.map((group) => (
            <StrategyGroup
              key={group.key}
              label={group.label}
              items={group.items}
              selectedId={selectedId}
              onCardClick={(id) => navigate(`/strategies/${id}`)}
            />
          ))}
        </div>
      )}
    </div>
  );
}
