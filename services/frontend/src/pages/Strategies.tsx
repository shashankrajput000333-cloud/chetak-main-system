import { useState, useMemo } from "react";
import {
  useReactTable,
  getCoreRowModel,
  getSortedRowModel,
  getFilteredRowModel,
  flexRender,
  type ColumnDef,
  type SortingState,
} from "@tanstack/react-table";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useStrategies } from "@/hooks/queries/useStrategies";
import { formatPnL, formatPercent } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import { Brain } from "lucide-react";
import {
  StrategyCard,
  type StrategyData,
  getStrategyCategory,
  CATEGORY_CONFIG,
  STATUS_CONFIG,
  type StrategyCategory,
} from "@/components/widgets/strategies";

type ViewMode = "grid" | "table" | "performance";

const STATUS_OPTIONS = ["all", "active", "degraded", "disabled"] as const;
const CATEGORY_OPTIONS: Array<StrategyCategory | "all"> = [
  "all",
  "momentum",
  "mean-reversion",
  "trend-following",
  "statistical",
  "ml",
  "options",
];

/**
 * Strategies page -- Three view modes:
 * 1. Card Grid (default): 4-column responsive grid of StrategyCards
 * 2. Table View: TanStack Table with all strategies, sortable columns
 * 3. Performance View: Ranked by Sharpe with horizontal progress bars
 */
export default function Strategies() {
  const { data, isLoading, error } = useStrategies();
  const [viewMode, setViewMode] = useState<ViewMode>("grid");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("all");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [sorting, setSorting] = useState<SortingState>([]);

  // Normalize API response to StrategyData[]
  const strategies: StrategyData[] = useMemo(() => {
    if (!data) return [];
    const raw = Array.isArray(data)
      ? data
      : (data as { strategies?: StrategyData[] }).strategies ?? [];
    return raw as StrategyData[];
  }, [data]);

  // Apply filters
  const filtered = useMemo(() => {
    return strategies.filter((s) => {
      // Status filter
      if (statusFilter !== "all") {
        const status = s.status ?? (s.is_active ? "active" : "disabled");
        if (status !== statusFilter) return false;
      }
      // Category filter
      if (categoryFilter !== "all") {
        if (getStrategyCategory(s.type) !== categoryFilter) return false;
      }
      // Search
      if (search) {
        const q = search.toLowerCase();
        const name = (s.name ?? s.type ?? s.id).toLowerCase();
        const symbols = (s.symbols ?? []).join(" ").toLowerCase();
        if (!name.includes(q) && !symbols.includes(q) && !s.type.toLowerCase().includes(q)) {
          return false;
        }
      }
      return true;
    });
  }, [strategies, statusFilter, categoryFilter, search]);

  // Table columns definition
  const columns: ColumnDef<StrategyData>[] = useMemo(
    () => [
      {
        accessorKey: "name",
        header: "Strategy",
        cell: ({ row }) => {
          const s = row.original;
          const status = s.status ?? (s.is_active ? "active" : "disabled");
          const statusCfg = STATUS_CONFIG[status] ?? STATUS_CONFIG.active;
          return (
            <div className="flex items-center gap-2">
              <div
                className="w-1.5 h-1.5 rounded-full shrink-0"
                style={{ backgroundColor: statusCfg.color }}
              />
              <span className="text-sm truncate">
                {s.name ?? s.type ?? s.id}
              </span>
            </div>
          );
        },
      },
      {
        accessorKey: "type",
        header: "Type",
        cell: ({ row }) => {
          const cat = getStrategyCategory(row.original.type);
          const cfg = CATEGORY_CONFIG[cat];
          return (
            <Badge
              className="text-[10px] px-1.5 py-0"
              style={{
                backgroundColor: cfg.bg,
                color: cfg.color,
                borderColor: "transparent",
              }}
            >
              {cfg.label}
            </Badge>
          );
        },
      },
      {
        accessorKey: "today_pnl",
        header: "P&L Today",
        cell: ({ row }) => {
          const pnl = row.original.today_pnl ?? 0;
          return (
            <span
              className={cn(
                "font-mono text-xs font-semibold",
                pnl >= 0
                  ? "text-[var(--color-profit)]"
                  : "text-[var(--color-loss)]",
              )}
            >
              {formatPnL(pnl)}
            </span>
          );
        },
      },
      {
        accessorKey: "sharpe_ratio",
        header: "Sharpe",
        cell: ({ row }) => (
          <span className="font-mono text-xs">
            {row.original.sharpe_ratio?.toFixed(2) ?? "--"}
          </span>
        ),
      },
      {
        accessorKey: "win_rate",
        header: "Win Rate",
        cell: ({ row }) => (
          <span className="font-mono text-xs">
            {row.original.win_rate != null
              ? formatPercent(row.original.win_rate)
              : "--"}
          </span>
        ),
      },
      {
        accessorKey: "total_trades",
        header: "Trades",
        cell: ({ row }) => (
          <span className="font-mono text-xs">
            {row.original.total_trades ?? "--"}
          </span>
        ),
      },
    ],
    [],
  );

  const table = useReactTable({
    data: filtered,
    columns,
    state: { sorting },
    onSortingChange: setSorting,
    getCoreRowModel: getCoreRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
  });

  // Loading state
  if (isLoading) {
    return (
      <div className="p-6" data-testid="page-strategies-loading">
        <div className="flex items-center justify-between mb-6">
          <Skeleton className="h-8 w-48 bg-[var(--color-surface-2)]" />
          <Skeleton className="h-9 w-64 bg-[var(--color-surface-2)]" />
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {Array.from({ length: 12 }).map((_, i) => (
            <Skeleton
              key={i}
              className="h-36 w-full bg-[var(--color-surface-2)] rounded-xl"
            />
          ))}
        </div>
      </div>
    );
  }

  // Error state
  if (error && !data) {
    return (
      <div
        className="flex items-center justify-center h-64 text-[var(--color-text-muted)] text-sm"
        data-testid="page-strategies-error"
      >
        Failed to load strategies
      </div>
    );
  }

  return (
    <div className="p-6" data-testid="page-strategies">
      {/* Header */}
      <div className="flex items-center justify-between mb-4">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-8 h-8 rounded-lg bg-[var(--color-primary-muted)]">
            <Brain className="w-4 h-4 text-[var(--color-primary)]" />
          </div>
          <div>
            <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">
              Strategies
            </h1>
            <p className="text-sm text-[var(--color-text-secondary)] mt-0.5">
              {filtered.length} of {strategies.length} autonomous strategies
            </p>
          </div>
        </div>
      </div>

      {/* Filter bar */}
      <div className="flex flex-wrap items-center gap-3 mb-4">
        <Input
          placeholder="Search strategies..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-48 h-8 text-sm bg-[var(--color-surface-1)] border-[var(--color-surface-3)] text-[var(--color-text-primary)]"
          data-testid="strategy-search"
        />
        <div className="flex items-center gap-1">
          {STATUS_OPTIONS.map((opt) => (
            <button
              key={opt}
              onClick={() => setStatusFilter(opt)}
              className={cn(
                "px-2 py-1 text-[11px] rounded transition-colors",
                statusFilter === opt
                  ? "bg-[var(--color-primary)] text-white"
                  : "text-[var(--color-text-secondary)] hover:bg-[rgba(255,255,255,0.05)]",
              )}
              data-testid={`filter-status-${opt}`}
            >
              {opt === "all" ? "All" : opt.charAt(0).toUpperCase() + opt.slice(1)}
            </button>
          ))}
        </div>
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className="h-8 px-2 text-[11px] rounded bg-[var(--color-surface-1)] border border-[var(--color-surface-3)] text-[var(--color-text-primary)]"
          data-testid="filter-category"
        >
          {CATEGORY_OPTIONS.map((opt) => (
            <option key={opt} value={opt}>
              {opt === "all" ? "All Types" : CATEGORY_CONFIG[opt as StrategyCategory]?.label ?? opt}
            </option>
          ))}
        </select>
      </div>

      {/* View mode tabs */}
      <Tabs
        value={viewMode}
        onValueChange={(v) => setViewMode(v as ViewMode)}
        className="mb-4"
      >
        <TabsList className="bg-[var(--color-surface-1)]">
          <TabsTrigger value="grid" data-testid="view-grid">
            Cards
          </TabsTrigger>
          <TabsTrigger value="table" data-testid="view-table">
            Table
          </TabsTrigger>
          <TabsTrigger value="performance" data-testid="view-performance">
            Performance
          </TabsTrigger>
        </TabsList>

        {/* Card Grid View */}
        <TabsContent value="grid">
          <div
            className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4"
            data-testid="strategy-grid"
          >
            {filtered.map((s) => (
              <StrategyCard key={s.id} strategy={s} />
            ))}
          </div>
          {filtered.length === 0 && (
            <div className="text-center text-[var(--color-text-muted)] text-sm py-12">
              No strategies match your filters
            </div>
          )}
        </TabsContent>

        {/* Table View */}
        <TabsContent value="table">
          <div
            className="rounded-lg border border-[var(--color-surface-3)] overflow-hidden"
            data-testid="strategy-table"
          >
            <table className="w-full text-sm">
              <thead>
                {table.getHeaderGroups().map((hg) => (
                  <tr
                    key={hg.id}
                    className="bg-[var(--color-surface-1)] border-b border-[var(--color-surface-3)]"
                  >
                    {hg.headers.map((header) => (
                      <th
                        key={header.id}
                        onClick={header.column.getToggleSortingHandler()}
                        className={cn(
                          "px-3 py-2 text-left text-[11px] uppercase tracking-wider",
                          "text-[var(--color-text-muted)] font-medium cursor-pointer",
                          "hover:text-[var(--color-text-secondary)]",
                        )}
                      >
                        <div className="flex items-center gap-1">
                          {header.isPlaceholder
                            ? null
                            : flexRender(
                                header.column.columnDef.header,
                                header.getContext(),
                              )}
                          {header.column.getIsSorted() === "asc" && " ^"}
                          {header.column.getIsSorted() === "desc" && " v"}
                        </div>
                      </th>
                    ))}
                  </tr>
                ))}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => (
                  <tr
                    key={row.id}
                    className="border-b border-[var(--color-surface-3)] hover:bg-[rgba(255,255,255,0.03)] transition-colors"
                  >
                    {row.getVisibleCells().map((cell) => (
                      <td key={cell.id} className="px-3 py-2">
                        {flexRender(
                          cell.column.columnDef.cell,
                          cell.getContext(),
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </TabsContent>

        {/* Performance View */}
        <TabsContent value="performance">
          <div className="space-y-2" data-testid="strategy-performance">
            {[...filtered]
              .sort(
                (a, b) => (b.sharpe_ratio ?? -999) - (a.sharpe_ratio ?? -999),
              )
              .map((s, idx) => {
                const sharpe = s.sharpe_ratio ?? 0;
                const maxSharpe = 3;
                const barWidth = Math.max(
                  0,
                  Math.min(100, ((sharpe + 1) / (maxSharpe + 1)) * 100),
                );
                const cat = getStrategyCategory(s.type);
                const catCfg = CATEGORY_CONFIG[cat];

                return (
                  <div
                    key={s.id}
                    className="flex items-center gap-3 px-3 py-2 rounded hover:bg-[rgba(255,255,255,0.03)] transition-colors"
                    data-testid={`perf-row-${s.id}`}
                  >
                    <span className="text-xs text-[var(--color-text-muted)] w-5 font-mono">
                      {idx + 1}
                    </span>
                    <span className="text-sm text-[var(--color-text-primary)] w-48 truncate">
                      {s.name ?? s.type ?? s.id}
                    </span>
                    <Badge
                      className="text-[10px] px-1.5 py-0 w-24 justify-center"
                      style={{
                        backgroundColor: catCfg.bg,
                        color: catCfg.color,
                        borderColor: "transparent",
                      }}
                    >
                      {catCfg.label}
                    </Badge>
                    <div className="flex-1 h-4 bg-[var(--color-surface-1)] rounded-full overflow-hidden">
                      <div
                        className="h-full rounded-full transition-all duration-300"
                        style={{
                          width: `${barWidth}%`,
                          backgroundColor:
                            sharpe >= 1
                              ? "var(--color-profit)"
                              : sharpe >= 0
                                ? "var(--color-primary)"
                                : "var(--color-loss)",
                        }}
                      />
                    </div>
                    <span
                      className={cn(
                        "font-mono text-xs w-12 text-right font-semibold",
                        sharpe >= 1
                          ? "text-[var(--color-profit)]"
                          : sharpe >= 0
                            ? "text-[var(--color-primary)]"
                            : "text-[var(--color-loss)]",
                      )}
                    >
                      {sharpe.toFixed(2)}
                    </span>
                  </div>
                );
              })}
          </div>
        </TabsContent>
      </Tabs>
    </div>
  );
}
