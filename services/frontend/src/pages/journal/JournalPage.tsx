/**
 * Trade Journal — forensic per-trade analysis for quant debugging.
 *
 * Shows: trade history table, per-trade detail expansion,
 * aggregate stats, strategy/symbol filters, slippage analysis.
 */
import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  BookOpen,
  TrendingUp,
  Clock,
  Target,
  Award,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Filter,
  ArrowUpDown,
} from "lucide-react";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { CardSpotlight } from "@/components/ui/card-spotlight";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { Skeleton } from "@/components/ui/skeleton";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";
import { formatINR, formatISTTime, formatISTDate } from "@/lib/formatters";
import { journalApi, type TradeEntry, type TradeStats } from "@/api/endpoints/journal";
import { strategiesApi } from "@/lib/api";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type SortKey = "pnl" | "slippage" | "hold" | "date";
type SortDir = "asc" | "desc";

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatHoldTime(seconds: number | null | undefined): string {
  if (seconds == null) return "--";
  if (seconds >= 3600) return `${(seconds / 3600).toFixed(1)}h`;
  return `${Math.round(seconds / 60)}m`;
}

function sortTrades(trades: TradeEntry[], key: SortKey, dir: SortDir): TradeEntry[] {
  const sorted = [...trades].sort((a, b) => {
    switch (key) {
      case "pnl":
        return a.realized_pnl - b.realized_pnl;
      case "slippage":
        return a.slippage_bps - b.slippage_bps;
      case "hold":
        return (a.hold_duration_sec ?? 0) - (b.hold_duration_sec ?? 0);
      case "date":
        return new Date(a.entry_time).getTime() - new Date(b.entry_time).getTime();
      default:
        return 0;
    }
  });
  return dir === "desc" ? sorted.reverse() : sorted;
}

// ---------------------------------------------------------------------------
// Stat Cards
// ---------------------------------------------------------------------------

function StatCards({ stats, isLoading }: { stats: TradeStats | undefined; isLoading: boolean }) {
  if (isLoading) {
    return (
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
        {Array.from({ length: 6 }).map((_, i) => (
          <Card key={i}>
            <CardContent className="py-4">
              <Skeleton className="mb-2 h-4 w-24" />
              <Skeleton className="h-7 w-20" />
            </CardContent>
          </Card>
        ))}
      </div>
    );
  }

  if (!stats) return null;

  const cards = [
    {
      label: "Win Rate",
      value: `${(stats.win_rate * 100).toFixed(1)}%`,
      icon: Target,
      color: stats.win_rate >= 0.5 ? "text-profit" : "text-loss",
    },
    {
      label: "Total P&L",
      value: formatINR(stats.total_pnl),
      icon: TrendingUp,
      color: stats.total_pnl >= 0 ? "text-profit" : "text-loss",
    },
    {
      label: "Profit Factor",
      value: stats.profit_factor.toFixed(2),
      icon: Award,
      color: stats.profit_factor >= 1 ? "text-profit" : "text-loss",
    },
    {
      label: "Avg Hold Time",
      value: formatHoldTime(stats.avg_hold_sec),
      icon: Clock,
      color: "text-foreground",
    },
    {
      label: "Avg Slippage",
      value: `${stats.avg_slippage_bps.toFixed(1)} bps`,
      icon: AlertTriangle,
      color: stats.avg_slippage_bps > 5 ? "text-loss" : "text-muted-foreground",
    },
    {
      label: "Expectancy",
      value: formatINR(stats.expectancy),
      icon: BookOpen,
      color: stats.expectancy >= 0 ? "text-profit" : "text-loss",
    },
  ];

  return (
    <div className="grid grid-cols-2 gap-4 lg:grid-cols-3 xl:grid-cols-6">
      {cards.map((c, i) => (
        <motion.div
          key={c.label}
          initial={{ opacity: 0, y: 10, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          transition={{ duration: 0.25, delay: i * 0.05 }}
        >
          <CardSpotlight className="h-full">
            <CardContent className="py-4">
              <div className="flex items-center gap-2 text-sm text-muted-foreground">
                <c.icon className="h-4 w-4" /> {c.label}
              </div>
              <p className={cn("mt-1 text-2xl font-semibold font-mono tabular-nums", c.color)}>
                {c.value}
              </p>
            </CardContent>
          </CardSpotlight>
        </motion.div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Win/Loss Distribution Bar
// ---------------------------------------------------------------------------

function WinLossBar({ stats }: { stats: TradeStats }) {
  const total = stats.winning_trades + stats.losing_trades;
  if (total === 0) return null;
  const winPct = (stats.winning_trades / total) * 100;

  return (
    <Card>
      <CardContent className="py-4">
        <div className="mb-2 flex items-center justify-between text-sm">
          <span className="text-profit font-mono tabular-nums">
            {stats.winning_trades}W ({winPct.toFixed(0)}%)
          </span>
          <span className="text-muted-foreground">Win / Loss Distribution</span>
          <span className="text-loss font-mono tabular-nums">
            {stats.losing_trades}L ({(100 - winPct).toFixed(0)}%)
          </span>
        </div>
        <div className="flex h-3 overflow-hidden rounded-full">
          <div className="bg-profit/60" style={{ width: `${winPct}%` }} />
          <div className="bg-loss/60 flex-1" />
        </div>
        <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
          <span>
            Best: <span className="text-profit font-mono tabular-nums">{formatINR(stats.best_trade_pnl)}</span>
          </span>
          <span>
            Worst: <span className="text-loss font-mono tabular-nums">{formatINR(stats.worst_trade_pnl)}</span>
          </span>
        </div>
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Trade Row (expandable)
// ---------------------------------------------------------------------------

function TradeRow({ trade }: { trade: TradeEntry }) {
  const [expanded, setExpanded] = useState(false);
  const isProfit = trade.realized_pnl >= 0;

  return (
    <>
      <tr
        className="cursor-pointer border-b border-border/40 hover:bg-muted/30 transition-colors"
        onClick={() => setExpanded(!expanded)}
        data-testid="trade-row"
      >
        <td className="px-3 py-2">
          {expanded ? (
            <ChevronDown className="h-4 w-4 text-muted-foreground" />
          ) : (
            <ChevronRight className="h-4 w-4 text-muted-foreground" />
          )}
        </td>
        <td className="px-3 py-2">
          <Badge
            variant={trade.side === "BUY" ? "default" : "destructive"}
            className="text-xs"
          >
            {trade.side}
          </Badge>
        </td>
        <td className="px-3 py-2 font-medium text-sm">{trade.symbol}</td>
        <td className="px-3 py-2 font-mono tabular-nums text-sm text-right">{trade.quantity}</td>
        <td className="px-3 py-2 font-mono tabular-nums text-sm text-right">
          {trade.entry_price.toFixed(2)}
        </td>
        <td className="px-3 py-2 font-mono tabular-nums text-sm text-right">
          {trade.exit_price != null ? trade.exit_price.toFixed(2) : "--"}
        </td>
        <td className={cn("px-3 py-2 font-mono tabular-nums text-sm text-right font-semibold", isProfit ? "text-profit" : "text-loss")}>
          {formatINR(trade.realized_pnl)}
        </td>
        <td className="px-3 py-2 font-mono tabular-nums text-sm text-right">
          {trade.slippage_bps.toFixed(1)}
        </td>
        <td className="px-3 py-2 font-mono tabular-nums text-sm text-right">
          {formatHoldTime(trade.hold_duration_sec)}
        </td>
        <td className="px-3 py-2 text-sm text-muted-foreground text-right">
          {formatISTDate(trade.entry_time)}
        </td>
      </tr>
      {expanded && (
        <tr className="bg-muted/20 border-b border-border/40" data-testid="trade-detail">
          <td colSpan={10} className="px-6 py-3">
            <div className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm md:grid-cols-4">
              <div>
                <span className="text-muted-foreground">Strategy</span>
                <p className="font-medium">{trade.strategy_name ?? trade.strategy_id}</p>
              </div>
              <div>
                <span className="text-muted-foreground">Entry Time</span>
                <p className="font-mono tabular-nums">{formatISTTime(trade.entry_time)}</p>
              </div>
              <div>
                <span className="text-muted-foreground">Exit Time</span>
                <p className="font-mono tabular-nums">
                  {trade.exit_time ? formatISTTime(trade.exit_time) : "--"}
                </p>
              </div>
              <div>
                <span className="text-muted-foreground">Exit Reason</span>
                <p>
                  {trade.exit_reason ? (
                    <Badge variant="outline" className="text-xs">
                      {trade.exit_reason}
                    </Badge>
                  ) : (
                    "--"
                  )}
                </p>
              </div>
              <div>
                <span className="text-muted-foreground">Algo ID</span>
                <p className="font-mono text-xs">{trade.algo_id ?? "--"}</p>
              </div>
              <div>
                <span className="text-muted-foreground">Order ID</span>
                <p className="font-mono text-xs">{trade.order_id ?? "--"}</p>
              </div>
              <div>
                <span className="text-muted-foreground">Broker</span>
                <p>{trade.broker ?? "--"}</p>
              </div>
              <div>
                <span className="text-muted-foreground">Slippage</span>
                <div className="mt-1 flex items-center gap-2">
                  <Progress
                    value={Math.min(trade.slippage_bps, 20) * 5}
                    className="h-2 flex-1"
                  />
                  <span className="font-mono tabular-nums text-xs">
                    {trade.slippage_bps.toFixed(1)} bps
                  </span>
                </div>
              </div>
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

// ---------------------------------------------------------------------------
// Sortable Column Header
// ---------------------------------------------------------------------------

function SortableHeader({
  label,
  sortKey,
  currentSort,
  currentDir,
  onSort,
}: {
  label: string;
  sortKey: SortKey;
  currentSort: SortKey;
  currentDir: SortDir;
  onSort: (key: SortKey) => void;
}) {
  const isActive = currentSort === sortKey;
  return (
    <th
      className="px-3 py-2 text-right text-xs font-medium text-muted-foreground cursor-pointer select-none hover:text-foreground transition-colors"
      onClick={() => onSort(sortKey)}
    >
      <span className="inline-flex items-center gap-1">
        {label}
        <ArrowUpDown className={cn("h-3 w-3", isActive && "text-primary")} />
        {isActive && (
          <span className="text-[10px] text-primary">
            {currentDir === "asc" ? "\u2191" : "\u2193"}
          </span>
        )}
      </span>
    </th>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------

export default function JournalPage() {
  // Filters
  const [strategyFilter, setStrategyFilter] = useState<string>("all");
  const [sideFilter, setSideFilter] = useState<string>("all");
  const [symbolSearch, setSymbolSearch] = useState("");

  // Sort
  const [sortKey, setSortKey] = useState<SortKey>("date");
  const [sortDir, setSortDir] = useState<SortDir>("desc");

  // Data
  const { data: strategiesData } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
    select: (res) => res.data ?? [],
  });

  const filters = useMemo(
    () => ({
      strategy_id: strategyFilter !== "all" ? strategyFilter : undefined,
      side: sideFilter !== "all" ? (sideFilter as "BUY" | "SELL") : undefined,
      symbol: symbolSearch || undefined,
    }),
    [strategyFilter, sideFilter, symbolSearch],
  );

  const { data: tradesData, isLoading: tradesLoading } = useQuery({
    queryKey: ["journal", "trades", filters],
    queryFn: () => journalApi.getTrades(filters),
  });

  const { data: stats, isLoading: statsLoading } = useQuery({
    queryKey: ["journal", "stats", strategyFilter],
    queryFn: () =>
      journalApi.getStats(
        strategyFilter !== "all" ? { strategy_id: strategyFilter } : undefined,
      ),
  });

  // Sort + filter locally (server may not support all filters)
  const sortedTrades = useMemo(() => {
    const trades = tradesData?.trades ?? [];
    return sortTrades(trades, sortKey, sortDir);
  }, [tradesData, sortKey, sortDir]);

  const handleSort = (key: SortKey) => {
    if (key === sortKey) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  };

  const strategies = strategiesData ?? [];
  const hasTrades = sortedTrades.length > 0;
  const hasStats = stats != null && stats.total_trades > 0;

  return (
    <div className="space-y-6">
      {/* Header */}
      <motion.h1
        className="flex items-center gap-2 text-2xl font-semibold"
        initial={{ opacity: 0, y: -8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
      >
        <BookOpen className="h-6 w-6" /> Trade Journal
      </motion.h1>

      {/* Stats Cards */}
      <StatCards stats={stats} isLoading={statsLoading} />

      {/* Win/Loss Bar */}
      {hasStats && <WinLossBar stats={stats} />}

      {/* Filters */}
      <Card>
        <CardContent className="py-4">
          <div className="flex flex-wrap items-center gap-3">
            <Filter className="h-4 w-4 text-muted-foreground" />

            <Select value={strategyFilter} onValueChange={setStrategyFilter}>
              <SelectTrigger className="w-48" aria-label="Strategy filter">
                <SelectValue placeholder="All Strategies" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Strategies</SelectItem>
                {strategies.map((s) => (
                  <SelectItem key={s.id} value={s.id}>
                    {s.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>

            <Select value={sideFilter} onValueChange={setSideFilter}>
              <SelectTrigger className="w-32" aria-label="Side filter">
                <SelectValue placeholder="All Sides" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All Sides</SelectItem>
                <SelectItem value="BUY">BUY</SelectItem>
                <SelectItem value="SELL">SELL</SelectItem>
              </SelectContent>
            </Select>

            <Input
              placeholder="Search symbol..."
              className="w-48"
              value={symbolSearch}
              onChange={(e) => setSymbolSearch(e.target.value)}
            />
          </div>
        </CardContent>
      </Card>

      {/* Trade Table */}
      <Card>
        <CardHeader className="pb-0">
          <div className="flex items-center justify-between">
            <span className="text-sm text-muted-foreground">
              {tradesData?.total_count ?? 0} trades
            </span>
          </div>
        </CardHeader>
        <CardContent className="p-0">
          {tradesLoading ? (
            <div className="space-y-2 p-4">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-10 w-full" />
              ))}
            </div>
          ) : !hasTrades ? (
            <div className="flex flex-col items-center justify-center py-16 text-muted-foreground">
              <BookOpen className="mb-3 h-10 w-10 opacity-40" />
              <p className="text-sm">
                No trades recorded yet - Deploy a strategy to start generating trades
              </p>
            </div>
          ) : (
            <ScrollArea className="w-full">
              <table className="w-full text-left">
                <thead>
                  <tr className="border-b border-border/60">
                    <th className="w-8 px-3 py-2" />
                    <th className="px-3 py-2 text-xs font-medium text-muted-foreground">Side</th>
                    <th className="px-3 py-2 text-xs font-medium text-muted-foreground">Symbol</th>
                    <th className="px-3 py-2 text-xs font-medium text-muted-foreground text-right">Qty</th>
                    <th className="px-3 py-2 text-xs font-medium text-muted-foreground text-right">Entry</th>
                    <th className="px-3 py-2 text-xs font-medium text-muted-foreground text-right">Exit</th>
                    <SortableHeader
                      label="P&L"
                      sortKey="pnl"
                      currentSort={sortKey}
                      currentDir={sortDir}
                      onSort={handleSort}
                    />
                    <SortableHeader
                      label="Slippage"
                      sortKey="slippage"
                      currentSort={sortKey}
                      currentDir={sortDir}
                      onSort={handleSort}
                    />
                    <SortableHeader
                      label="Hold"
                      sortKey="hold"
                      currentSort={sortKey}
                      currentDir={sortDir}
                      onSort={handleSort}
                    />
                    <SortableHeader
                      label="Date"
                      sortKey="date"
                      currentSort={sortKey}
                      currentDir={sortDir}
                      onSort={handleSort}
                    />
                  </tr>
                </thead>
                <tbody>
                  {sortedTrades.map((trade) => (
                    <TradeRow key={trade.id} trade={trade} />
                  ))}
                </tbody>
              </table>
            </ScrollArea>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
