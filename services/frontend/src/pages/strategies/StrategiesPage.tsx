import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { strategiesApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Activity } from "lucide-react";
import { cn } from "@/lib/utils";
import { useStrategyNav } from "@/hooks/useStrategyNav";

// ---------------------------------------------------------------------------
// Strategy Type Grouping (Enhancement E2)
// ---------------------------------------------------------------------------

const STRATEGY_GROUPS: { label: string; types: string[] }[] = [
  { label: "Momentum", types: ["momentum", "opening_range_breakout", "volume_breakout", "gap_and_go", "chartink_momentum"] },
  { label: "Trend", types: ["trend", "ema_crossover", "rsi_adx_trend", "atr_channel", "mtf_confluence"] },
  { label: "Mean Reversion", types: ["mean_reversion", "bollinger_breakout", "pivot_bounce", "obv_divergence"] },
  { label: "Volatility", types: ["volatility", "vwap_momentum"] },
  { label: "Options", types: ["options", "covered_call", "bull_call_spread", "iron_condor", "straddle"] },
  { label: "ML & Special", types: ["ml_signal", "pair_trading"] },
];

function groupStrategies(strategies: Strategy[]): { label: string; items: Strategy[] }[] {
  const groups: { label: string; items: Strategy[] }[] = [];
  const placed = new Set<string>();

  for (const group of STRATEGY_GROUPS) {
    const items = strategies.filter((s) => {
      const t = (s.type ?? s.strategy_type ?? "").toLowerCase();
      return group.types.some((gt) => t.includes(gt));
    });
    if (items.length > 0) {
      items.forEach((s) => placed.add(s.id));
      groups.push({ label: group.label, items });
    }
  }

  const remaining = strategies.filter((s) => !placed.has(s.id));
  if (remaining.length > 0) {
    groups.push({ label: "Other", items: remaining });
  }

  return groups;
}

// ---------------------------------------------------------------------------
// Strategy Card (read-only)
// ---------------------------------------------------------------------------

const statusColor: Record<string, string> = {
  active: "bg-emerald-500",
  warming: "bg-amber-500",
  paused: "bg-muted-foreground",
  halted: "bg-destructive",
  stopped: "bg-muted-foreground",
  inactive: "bg-muted-foreground",
};

function StrategyCard({ strategy, onClick, selected }: { strategy: Strategy; onClick: () => void; selected?: boolean }) {
  const pnl = (strategy.parameters as Record<string, unknown>)?.["pnl"] as number | undefined;
  const status = strategy.status ?? (strategy.enabled ? "active" : "stopped");

  return (
    <Card
      className={cn(
        "cursor-pointer transition-colors hover:bg-muted/30",
        selected && "ring-2 ring-primary bg-primary/5",
      )}
      onClick={onClick}
    >
      <CardContent className="p-4 space-y-2">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h3 className="truncate text-sm font-medium">{strategy.name}</h3>
            <p className="text-[11px] text-muted-foreground capitalize">
              {(strategy.type ?? strategy.strategy_type ?? "—").replace(/_/g, " ")}
            </p>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <div className={cn("h-2 w-2 rounded-full", statusColor[status] ?? statusColor.stopped)} />
            <span className="text-[11px] text-muted-foreground capitalize">{status}</span>
          </div>
        </div>

        <div className="flex flex-wrap gap-1">
          {(strategy.symbols ?? []).slice(0, 3).map((sym) => (
            <Badge key={sym} variant="secondary" className="text-[10px]">
              {sym}
            </Badge>
          ))}
          {(strategy.symbols ?? []).length > 3 && (
            <Badge variant="secondary" className="text-[10px]">
              +{strategy.symbols.length - 3}
            </Badge>
          )}
        </div>

        <div className="flex items-center justify-between">
          {pnl != null ? (
            <span className={cn(
              "font-mono-price text-sm font-semibold",
              pnl >= 0 ? "text-profit" : "text-loss",
            )}>
              {pnl >= 0 ? "+" : ""}₹{pnl.toFixed(0)}
            </span>
          ) : (
            <span className="text-xs text-muted-foreground">—</span>
          )}
        </div>
      </CardContent>
    </Card>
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
  const activeCount = strategies.filter((s) => s.status === "active" || s.enabled).length;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold">Strategy Monitor</h1>
          <p className="text-sm text-muted-foreground">
            {strategies.length} strategies · {activeCount} active
          </p>
        </div>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-lg" />
          ))}
        </div>
      ) : strategies.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-12">
            <Activity className="mb-3 h-10 w-10 text-muted-foreground opacity-40" />
            <p className="text-muted-foreground">No strategies loaded</p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-6">
          {groups.map((group) => {
            const groupPnl = group.items.reduce((sum, s) => {
              const p = (s.parameters as Record<string, unknown>)?.["pnl"] as number | undefined;
              return sum + (p ?? 0);
            }, 0);

            return (
              <div key={group.label}>
                <div className="mb-2 flex items-center justify-between">
                  <h2 className="text-sm font-medium text-muted-foreground uppercase tracking-wider">
                    {group.label}
                    <span className="ml-2 text-xs font-normal">({group.items.length})</span>
                  </h2>
                  {groupPnl !== 0 && (
                    <span className={cn(
                      "font-mono-price text-xs font-medium",
                      groupPnl >= 0 ? "text-profit" : "text-loss",
                    )}>
                      {groupPnl >= 0 ? "+" : ""}₹{groupPnl.toFixed(0)}
                    </span>
                  )}
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {group.items.map((s) => (
                    <StrategyCard
                      key={s.id}
                      strategy={s}
                      selected={s.id === selectedId}
                      onClick={() => navigate(`/strategies/${s.id}`)}
                    />
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
