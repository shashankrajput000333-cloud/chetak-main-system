import { useMemo } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useStrategy, useStrategyMetrics } from "@/hooks/queries/useStrategies";
import { useJournalEntries } from "@/hooks/queries/useJournal";
import { formatPnL, formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import {
  getStrategyCategory,
  CATEGORY_CONFIG,
  STATUS_CONFIG,
  type StrategyData,
  type TradeEntry,
} from "@/components/widgets/strategies/types";
import { CandlestickWidget } from "@/components/widgets/strategies/CandlestickWidget";
import { RegimeEquityWidget } from "@/components/widgets/strategies/RegimeEquityWidget";
import { MonthlyHeatmap } from "@/components/widgets/strategies/MonthlyHeatmap";
import { RollingSharpe } from "@/components/widgets/strategies/RollingSharpe";
import { DrawdownWidget } from "@/components/widgets/strategies/DrawdownWidget";
import { TradeScatter } from "@/components/widgets/strategies/TradeScatter";
import { DecisionAudit } from "@/components/widgets/strategies/DecisionAudit";

/**
 * KPI card for strategy overview header.
 */
function KPICard({
  label,
  value,
  colorClass,
}: {
  label: string;
  value: string;
  colorClass?: string;
}) {
  return (
    <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
      <CardContent className="p-3">
        <p className="text-[10px] uppercase tracking-wider text-[var(--color-text-muted)] mb-1">
          {label}
        </p>
        <p
          className={cn(
            "font-mono text-lg font-semibold",
            colorClass ?? "text-[var(--color-text-primary)]",
          )}
        >
          {value}
        </p>
      </CardContent>
    </Card>
  );
}

/**
 * StrategyDetail page -- Deep-dive into a single strategy.
 *
 * Header: name + type badge + status + P&L
 * Tabs:
 *   Overview: Candlestick + KPI cards
 *   Performance: Regime equity + monthly heatmap + rolling Sharpe + drawdown
 *   Trades: Trade scatter + decision audit trail
 *   Backtest: Placeholder for WP-10
 */
export default function StrategyDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const { data: strategyRaw, isLoading, error } = useStrategy(id ?? "");
  const { data: metricsRaw } = useStrategyMetrics(id ?? "");
  const { data: journalRaw } = useJournalEntries();

  // Normalize strategy data
  const strategy: StrategyData | null = useMemo(() => {
    if (!strategyRaw) return null;
    return strategyRaw as StrategyData;
  }, [strategyRaw]);

  // Normalize metrics
  const metrics = useMemo(() => {
    if (!metricsRaw) return null;
    return metricsRaw as {
      sharpe_ratio?: number;
      sortino_ratio?: number;
      win_rate?: number;
      total_trades?: number;
      max_drawdown?: number;
      profit_factor?: number;
      avg_holding_time?: number;
    };
  }, [metricsRaw]);

  // Filter journal trades for this strategy
  const trades: TradeEntry[] = useMemo(() => {
    if (!journalRaw || !id) return [];
    const entries = Array.isArray(journalRaw)
      ? journalRaw
      : (journalRaw as { entries?: TradeEntry[] }).entries ?? [];
    return (entries as TradeEntry[]).filter(
      (t) => t.strategy_id === id,
    );
  }, [journalRaw, id]);

  // Loading
  if (isLoading) {
    return (
      <div className="p-6 space-y-4" data-testid="page-strategy-detail-loading">
        <Skeleton className="h-10 w-64 bg-[var(--color-surface-2)]" />
        <div className="grid grid-cols-4 gap-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton
              key={i}
              className="h-20 bg-[var(--color-surface-2)] rounded-xl"
            />
          ))}
        </div>
        <Skeleton className="h-80 w-full bg-[var(--color-surface-2)] rounded-xl" />
      </div>
    );
  }

  // Error
  if (error || !strategy) {
    return (
      <div
        className="flex flex-col items-center justify-center h-64 gap-3"
        data-testid="page-strategy-detail-error"
      >
        <p className="text-[var(--color-text-muted)] text-sm">
          {error ? "Failed to load strategy" : "Strategy not found"}
        </p>
        <Button
          variant="outline"
          size="sm"
          onClick={() => navigate("/strategies")}
        >
          Back to Strategies
        </Button>
      </div>
    );
  }

  const category = getStrategyCategory(strategy.type);
  const catConfig = CATEGORY_CONFIG[category];
  const status = strategy.status ?? (strategy.is_active ? "active" : "disabled");
  const statusConfig = STATUS_CONFIG[status] ?? STATUS_CONFIG.active;
  const pnl = strategy.today_pnl ?? 0;
  const symbol = strategy.symbols?.[0] ?? "";
  const sharpe = metrics?.sharpe_ratio ?? strategy.sharpe_ratio;
  const winRate = metrics?.win_rate ?? strategy.win_rate;
  const totalTrades = metrics?.total_trades ?? strategy.total_trades;
  const maxDD = metrics?.max_drawdown ?? strategy.max_drawdown;

  return (
    <div className="p-6" data-testid="page-strategy-detail">
      {/* Back button */}
      <button
        onClick={() => navigate("/strategies")}
        className="text-xs text-[var(--color-text-muted)] hover:text-[var(--color-text-secondary)] mb-3 transition-colors"
        data-testid="back-to-strategies"
      >
        &larr; All Strategies
      </button>

      {/* Header */}
      <div className="flex items-center gap-3 mb-4">
        <div
          className="w-2.5 h-2.5 rounded-full"
          style={{ backgroundColor: statusConfig.color }}
        />
        <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">
          {strategy.name ?? strategy.type ?? strategy.id}
        </h1>
        <Badge
          className="text-[10px] px-1.5 py-0"
          style={{
            backgroundColor: catConfig.bg,
            color: catConfig.color,
            borderColor: "transparent",
          }}
        >
          {catConfig.label}
        </Badge>
        <span
          className={cn(
            "font-mono text-sm font-semibold ml-auto",
            pnl >= 0
              ? "text-[var(--color-profit)]"
              : "text-[var(--color-loss)]",
          )}
          data-testid="strategy-pnl"
        >
          {formatPnL(pnl)}
        </span>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
        <KPICard
          label="Sharpe Ratio"
          value={sharpe != null ? sharpe.toFixed(2) : "--"}
          colorClass={
            sharpe != null
              ? sharpe >= 1
                ? "text-[var(--color-profit)]"
                : sharpe >= 0
                  ? "text-[var(--color-primary)]"
                  : "text-[var(--color-loss)]"
              : undefined
          }
        />
        <KPICard
          label="Win Rate"
          value={winRate != null ? formatPercent(winRate) : "--"}
        />
        <KPICard
          label="Total Trades"
          value={totalTrades != null ? String(totalTrades) : "--"}
        />
        <KPICard
          label="Max Drawdown"
          value={maxDD != null ? formatPercent(maxDD) : "--"}
          colorClass="text-[var(--color-loss)]"
        />
      </div>

      {/* Tabbed content */}
      <Tabs defaultValue="overview">
        <TabsList className="bg-[var(--color-surface-1)]">
          <TabsTrigger value="overview" data-testid="tab-overview">
            Overview
          </TabsTrigger>
          <TabsTrigger value="performance" data-testid="tab-performance">
            Performance
          </TabsTrigger>
          <TabsTrigger value="trades" data-testid="tab-trades">
            Trades
          </TabsTrigger>
          <TabsTrigger value="backtest" data-testid="tab-backtest">
            Backtest
          </TabsTrigger>
        </TabsList>

        {/* Overview Tab */}
        <TabsContent value="overview" className="mt-4">
          <div className="space-y-4">
            {symbol && (
              <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
                <CardContent className="p-4">
                  <h3 className="text-sm font-medium text-[var(--color-text-secondary)] mb-2">
                    {symbol} Price Chart
                  </h3>
                  <CandlestickWidget symbol={symbol} />
                </CardContent>
              </Card>
            )}
            {!symbol && (
              <div className="text-center text-[var(--color-text-muted)] text-sm py-8">
                No symbol configured for this strategy
              </div>
            )}
          </div>
        </TabsContent>

        {/* Performance Tab */}
        <TabsContent value="performance" className="mt-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
              <CardContent className="p-4">
                <h3 className="text-sm font-medium text-[var(--color-text-secondary)] mb-2">
                  Regime-Shaded Equity Curve
                </h3>
                <RegimeEquityWidget strategyId={id!} />
              </CardContent>
            </Card>
            <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
              <CardContent className="p-4">
                <h3 className="text-sm font-medium text-[var(--color-text-secondary)] mb-2">
                  Monthly Returns Heatmap
                </h3>
                <MonthlyHeatmap strategyId={id} />
              </CardContent>
            </Card>
            <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
              <CardContent className="p-4">
                <h3 className="text-sm font-medium text-[var(--color-text-secondary)] mb-2">
                  Rolling 20-Day Sharpe
                </h3>
                <RollingSharpe strategyId={id} />
              </CardContent>
            </Card>
            <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
              <CardContent className="p-4">
                <h3 className="text-sm font-medium text-[var(--color-text-secondary)] mb-2">
                  Drawdown
                </h3>
                <DrawdownWidget strategyId={id} />
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* Trades Tab */}
        <TabsContent value="trades" className="mt-4">
          <div className="space-y-4">
            <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
              <CardContent className="p-4">
                <h3 className="text-sm font-medium text-[var(--color-text-secondary)] mb-2">
                  Trade Distribution
                </h3>
                <TradeScatter trades={trades} />
              </CardContent>
            </Card>
            <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
              <CardContent className="p-4">
                <h3 className="text-sm font-medium text-[var(--color-text-secondary)] mb-2">
                  Decision Audit Trail
                </h3>
                <DecisionAudit trades={trades} />
              </CardContent>
            </Card>
          </div>
        </TabsContent>

        {/* Backtest Tab (Placeholder for WP-10) */}
        <TabsContent value="backtest" className="mt-4">
          <div
            className="flex items-center justify-center h-48 text-[var(--color-text-muted)] text-sm"
            data-testid="backtest-placeholder"
          >
            Backtest integration coming in WP-10
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
