import { useState, useMemo, useRef } from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import { ArrowUpDown } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useUniverse } from "../hooks";
import { cn } from "@/lib/utils";
import { formatPercent } from "@/lib/formatters";
type SortKey = "rank" | "symbol" | "predicted_return" | "sector" | "confidence";
type SortDir = "asc" | "desc";

const SECTOR_COLORS: Record<string, string> = {
  "Oil & Gas": "bg-orange-500/15 text-orange-400 border-orange-500/30",
  Banking: "bg-blue-500/15 text-blue-400 border-blue-500/30",
  IT: "bg-purple-500/15 text-purple-400 border-purple-500/30",
  Pharma: "bg-green-500/15 text-green-400 border-green-500/30",
  Auto: "bg-red-500/15 text-red-400 border-red-500/30",
  FMCG: "bg-yellow-500/15 text-yellow-400 border-yellow-500/30",
  Metals: "bg-slate-500/15 text-slate-400 border-slate-500/30",
  Telecom: "bg-cyan-500/15 text-cyan-400 border-cyan-500/30",
};

function getSectorColor(sector: string) {
  return SECTOR_COLORS[sector] ?? "bg-[var(--color-primary)]/15 text-[var(--color-primary)] border-[var(--color-primary)]/30";
}

const ROW_HEIGHT = 40;
const COL_GRID = "grid-cols-[4rem_1fr_12rem_6rem_1fr]";

export function UniverseTab() {
  const { data, isLoading, isError } = useUniverse();
  const [sortKey, setSortKey] = useState<SortKey>("rank");
  const [sortDir, setSortDir] = useState<SortDir>("asc");
  const parentRef = useRef<HTMLDivElement>(null);

  const sorted = useMemo(() => {
    if (!data?.rankings) return [];
    return [...data.rankings].sort((a, b) => {
      const aVal = a[sortKey];
      const bVal = b[sortKey];
      const cmp = typeof aVal === "string" ? aVal.localeCompare(bVal as string) : (aVal as number) - (bVal as number);
      return sortDir === "asc" ? cmp : -cmp;
    });
  }, [data?.rankings, sortKey, sortDir]);

  const virtualizer = useVirtualizer({
    count: sorted.length,
    getScrollElement: () => parentRef.current,
    estimateSize: () => ROW_HEIGHT,
    overscan: 10,
  });

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
  }

  function ariaSort(key: SortKey): "ascending" | "descending" | "none" {
    if (sortKey !== key) return "none";
    return sortDir === "asc" ? "ascending" : "descending";
  }

  if (isLoading) return <LoadingSkeleton rows={8} />;
  if (isError || !data) return <EmptyState title="Universe data unavailable" description="Could not load universe rankings" />;

  const headers: { key: SortKey; label: string; className?: string }[] = [
    { key: "rank", label: "Rank", className: "w-16 text-right" },
    { key: "symbol", label: "Symbol" },
    { key: "predicted_return", label: "Predicted Return", className: "w-48" },
    { key: "confidence", label: "Confidence", className: "w-24 text-right" },
    { key: "sector", label: "Sector" },
  ];

  return (
    <div className="space-y-4 pt-4 animate-fade-in">
      <div className="flex items-center justify-between">
        <p className="text-sm text-[var(--color-text-secondary)]">
          {data.selected_count} selected of {data.rankings.length} stocks
        </p>
      </div>

      <Card className="border border-[var(--color-border)]">
        <CardContent className="p-0">
          {/* Sticky header */}
          <div
            className={cn(
              "grid border-b-2 border-[var(--color-border)] bg-[var(--color-surface-1)] shadow-[0_1px_0_var(--color-primary)/10]",
              COL_GRID,
            )}
            role="row"
          >
            {headers.map((h) => (
              <div
                key={h.key}
                role="columnheader"
                aria-sort={ariaSort(h.key)}
                className={cn(
                  "px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] cursor-pointer hover:text-[var(--color-text-primary)] select-none transition-colors duration-150",
                  h.className,
                )}
                onClick={() => toggleSort(h.key)}
              >
                <span className="inline-flex items-center gap-1">
                  {h.label}
                  {sortKey === h.key && (
                    <ArrowUpDown size={12} className="text-[var(--color-primary)]" />
                  )}
                </span>
              </div>
            ))}
          </div>

          {/* Virtualized scrollable body */}
          <div
            ref={parentRef}
            className="overflow-auto max-h-[calc(100vh-280px)]"
            role="table"
            aria-label="Universe rankings"
          >
            <div style={{ height: virtualizer.getTotalSize(), position: "relative" }}>
              {virtualizer.getVirtualItems().map((virtualRow) => {
                const row = sorted[virtualRow.index];
                const isOdd = virtualRow.index % 2 === 1;
                return (
                  <div
                    key={row.symbol}
                    role="row"
                    aria-selected={row.selected}
                    className={cn(
                      "grid items-center border-b border-[var(--color-border)]/50 hover:bg-[var(--color-surface-2)] transition-colors duration-150",
                      COL_GRID,
                      isOdd && "bg-[var(--color-surface-1)]/50",
                      row.selected && "border-l-2 border-l-[var(--color-primary)] bg-[var(--color-primary-muted)]",
                    )}
                    style={{
                      position: "absolute",
                      top: 0,
                      left: 0,
                      width: "100%",
                      height: `${virtualRow.size}px`,
                      transform: `translateY(${virtualRow.start}px)`,
                    }}
                  >
                    <div className="px-3 py-2 text-right font-mono tabular-nums text-[var(--color-text-muted)] text-sm">
                      {row.rank}
                    </div>
                    <div className="px-3 py-2 font-mono text-[var(--color-text-primary)] text-sm">
                      {row.symbol}
                    </div>
                    <div className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-2 rounded-full bg-[var(--color-surface-2)] overflow-hidden">
                          <div
                            className="h-full rounded-full transition-all"
                            style={{
                              width: `${Math.min(100, row.predicted_return * 100)}%`,
                              background: "linear-gradient(90deg, var(--color-primary), var(--color-primary-hover))",
                            }}
                          />
                        </div>
                        <span className="text-xs font-mono tabular-nums text-[var(--color-text-secondary)] w-12 text-right">
                          {formatPercent(row.predicted_return * 100)}
                        </span>
                      </div>
                    </div>
                    <div className="px-3 py-2 text-right font-mono tabular-nums text-[var(--color-text-secondary)] text-sm">
                      {formatPercent(row.confidence * 100)}
                    </div>
                    <div className="px-3 py-2">
                      <Badge variant="outline" className={getSectorColor(row.sector)}>
                        {row.sector}
                      </Badge>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
