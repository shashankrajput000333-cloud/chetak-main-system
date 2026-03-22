import { useState, useMemo } from "react";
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

export function UniverseTab() {
  const { data, isLoading, isError } = useUniverse();
  const [sortKey, setSortKey] = useState<SortKey>("rank");
  const [sortDir, setSortDir] = useState<SortDir>("asc");

  const sorted = useMemo(() => {
    if (!data?.rankings) return [];
    return [...data.rankings].sort((a, b) => {
      const aVal = a[sortKey];
      const bVal = b[sortKey];
      const cmp = typeof aVal === "string" ? aVal.localeCompare(bVal as string) : (aVal as number) - (bVal as number);
      return sortDir === "asc" ? cmp : -cmp;
    });
  }, [data?.rankings, sortKey, sortDir]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("asc");
    }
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
    <div className="space-y-4 pt-4">
      <div className="flex items-center justify-between">
        <p className="text-sm text-[var(--color-text-secondary)]">
          {data.selected_count} selected of {data.rankings.length} stocks
        </p>
      </div>

      <Card>
        <CardContent className="p-0">
          <div className="overflow-auto max-h-[calc(100vh-280px)]">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-[var(--color-surface-1)] border-b border-[var(--color-border)]">
                <tr>
                  {headers.map((h) => (
                    <th
                      key={h.key}
                      className={cn(
                        "px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] cursor-pointer hover:text-[var(--color-text-primary)] select-none",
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
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {sorted.map((row) => (
                  <tr
                    key={row.symbol}
                    className={cn(
                      "border-b border-[var(--color-border)]/50 hover:bg-[var(--color-surface-2)]",
                      row.selected && "border-l-2 border-l-[var(--color-primary)]",
                    )}
                  >
                    <td className="px-3 py-2 text-right font-mono tabular-nums text-[var(--color-text-muted)]">
                      {row.rank}
                    </td>
                    <td className="px-3 py-2 font-mono text-[var(--color-text-primary)]">
                      {row.symbol}
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex items-center gap-2">
                        <div className="flex-1 h-2 rounded-full bg-[var(--color-surface-2)] overflow-hidden">
                          <div
                            className="h-full rounded-full bg-[var(--color-primary)] transition-all"
                            style={{ width: `${Math.min(100, row.predicted_return * 100)}%` }}
                          />
                        </div>
                        <span className="text-xs font-mono tabular-nums text-[var(--color-text-secondary)] w-12 text-right">
                          {formatPercent(row.predicted_return * 100)}
                        </span>
                      </div>
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums text-[var(--color-text-secondary)]">
                      {formatPercent(row.confidence * 100)}
                    </td>
                    <td className="px-3 py-2">
                      <Badge variant="outline" className={getSectorColor(row.sector)}>
                        {row.sector}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
