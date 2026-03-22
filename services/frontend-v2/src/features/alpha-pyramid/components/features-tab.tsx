import { useState, useMemo } from "react";
import { ArrowUpDown } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
  LabelList,
} from "recharts";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { useFeatureStatus, useFeatureImportance, useFeatureFreshness } from "../hooks";
import { formatIndianNumber, formatIST } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import {
  CHART_TOOLTIP_STYLE,
  CHART_GRID_STYLE,
  CHART_AXIS_TICK,
  CHART_AXIS_LINE,
} from "../chart-theme";

function StatusPanel() {
  const { data, isLoading, isError } = useFeatureStatus();

  if (isLoading) return <LoadingSkeleton rows={2} />;
  if (isError || !data) return <EmptyState title="Feature status unavailable" />;

  const kpis = [
    { label: "Total Vectors", value: formatIndianNumber(data.total_vectors) },
    { label: "Symbols Covered", value: String(data.symbols_covered) },
    { label: "Latest Update", value: formatIST(data.latest, { dateStyle: "medium", timeStyle: "short" }) },
    { label: "Version", value: data.version },
  ];

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-4 pt-4">
      {kpis.map((k, idx) => (
        <Card
          key={k.label}
          className="border border-[var(--color-border)] hover:border-[var(--color-primary)]/30 transition-colors duration-200 animate-fade-in"
          style={{ animationDelay: `${idx * 50}ms` }}
        >
          <CardContent className="p-4">
            <p className="text-xs text-[var(--color-text-secondary)] mb-1">{k.label}</p>
            <p className="text-lg font-semibold font-mono tabular-nums text-[var(--color-text-primary)]">
              {k.value}
            </p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

function ImportancePanel() {
  const { data, isLoading, isError } = useFeatureImportance();

  const sorted = useMemo(() => {
    if (!data) return [];
    return [...data].sort((a, b) => Math.abs(b.importance) - Math.abs(a.importance));
  }, [data]);

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (isError || !data) return <EmptyState title="Feature importance unavailable" />;

  return (
    <div className="pt-4">
      <Card className="border border-[var(--color-border)] animate-fade-in">
        <CardContent className="pt-4">
          <ResponsiveContainer width="100%" height={Math.max(300, sorted.length * 28)}>
            <BarChart
              data={sorted}
              layout="vertical"
              margin={{ top: 5, right: 50, left: 140, bottom: 5 }}
            >
              <CartesianGrid {...CHART_GRID_STYLE} />
              <XAxis
                type="number"
                tick={CHART_AXIS_TICK}
                axisLine={CHART_AXIS_LINE}
              />
              <YAxis
                dataKey="feature"
                type="category"
                tick={{ ...CHART_AXIS_TICK, fontSize: 11 }}
                axisLine={CHART_AXIS_LINE}
                width={130}
              />
              <Tooltip
                contentStyle={CHART_TOOLTIP_STYLE}
                formatter={(value: number) => [value.toFixed(4), "Importance"]}
              />
              <Bar dataKey="importance" radius={[0, 4, 4, 0]}>
                <LabelList
                  dataKey="importance"
                  position="right"
                  formatter={(v: number) => v.toFixed(3)}
                  style={{ fill: "var(--color-text-muted)", fontSize: 10 }}
                />
                {sorted.map((entry, idx) => (
                  <Cell
                    key={idx}
                    fill={entry.importance >= 0 ? "var(--color-primary)" : "var(--color-loss)"}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </div>
  );
}

function ageColor(minutes: number): string {
  if (minutes < 5) return "text-[var(--color-profit)]";
  if (minutes < 30) return "text-[var(--color-warn)]";
  return "text-[var(--color-loss)]";
}

type FreshnessSort = "symbol" | "age_minutes";

function FreshnessPanel() {
  const { data, isLoading, isError } = useFeatureFreshness();
  const [sortKey, setSortKey] = useState<FreshnessSort>("age_minutes");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const sorted = useMemo(() => {
    if (!data?.symbols) return [];
    return [...data.symbols].sort((a, b) => {
      const cmp = sortKey === "symbol"
        ? a.symbol.localeCompare(b.symbol)
        : a.age_minutes - b.age_minutes;
      return sortDir === "asc" ? cmp : -cmp;
    });
  }, [data?.symbols, sortKey, sortDir]);

  function toggleSort(key: FreshnessSort) {
    if (sortKey === key) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDir("desc");
    }
  }

  if (isLoading) return <LoadingSkeleton rows={6} />;
  if (isError || !data) return <EmptyState title="Freshness data unavailable" />;

  return (
    <div className="space-y-3 pt-4">
      <p className="text-sm text-[var(--color-text-secondary)]" aria-live="polite">
        {data.stale_count} stale symbols of {data.symbols.length} total
      </p>
      <Card className="border border-[var(--color-border)] animate-fade-in">
        <CardContent className="p-0">
          <div className="overflow-auto max-h-[calc(100vh-360px)]">
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-[var(--color-surface-1)] border-b border-[var(--color-border)] shadow-[0_1px_0_var(--color-border)]">
                <tr>
                  <th
                    role="columnheader"
                    scope="col"
                    aria-sort={sortKey === "symbol" ? (sortDir === "asc" ? "ascending" : "descending") : "none"}
                    className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-left cursor-pointer"
                    onClick={() => toggleSort("symbol")}
                  >
                    <span className="inline-flex items-center gap-1">
                      Symbol
                      {sortKey === "symbol" && <ArrowUpDown size={12} className="text-[var(--color-primary)]" />}
                    </span>
                  </th>
                  <th role="columnheader" scope="col" className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-left">
                    Latest
                  </th>
                  <th
                    role="columnheader"
                    scope="col"
                    aria-sort={sortKey === "age_minutes" ? (sortDir === "asc" ? "ascending" : "descending") : "none"}
                    className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-right cursor-pointer"
                    onClick={() => toggleSort("age_minutes")}
                  >
                    <span className="inline-flex items-center gap-1 justify-end">
                      Age (min)
                      {sortKey === "age_minutes" && <ArrowUpDown size={12} className="text-[var(--color-primary)]" />}
                    </span>
                  </th>
                  <th role="columnheader" scope="col" className="px-3 py-2 text-xs font-medium text-[var(--color-text-secondary)] text-center">
                    Status
                  </th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((row, idx) => (
                  <tr
                    key={row.symbol}
                    className={cn(
                      "border-b border-[var(--color-border)]/50 hover:bg-[var(--color-surface-2)] transition-colors duration-150",
                      idx % 2 === 0 && "bg-[var(--color-surface-1)]/50",
                    )}
                  >
                    <td className="px-3 py-2 font-mono text-[var(--color-text-primary)]">
                      {row.symbol}
                    </td>
                    <td className="px-3 py-2 text-[var(--color-text-secondary)]">
                      {row.latest ? formatIST(row.latest, { timeStyle: "medium" }) : "—"}
                    </td>
                    <td className={cn("px-3 py-2 text-right font-mono tabular-nums", ageColor(row.age_minutes))}>
                      {row.age_minutes.toFixed(1)}
                    </td>
                    <td className="px-3 py-2 text-center">
                      {row.stale ? (
                        <Badge className="bg-[var(--color-loss)]/15 text-[var(--color-loss)] border-[var(--color-loss)]/30 animate-pulse-glow">
                          Stale
                        </Badge>
                      ) : (
                        <Badge className="bg-[var(--color-profit)]/15 text-[var(--color-profit)] border-[var(--color-profit)]/30">
                          Fresh
                        </Badge>
                      )}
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

export function FeaturesTab() {
  return (
    <div className="pt-4">
      <Tabs defaultValue="status">
        <TabsList>
          <TabsTrigger value="status">Status</TabsTrigger>
          <TabsTrigger value="importance">Importance</TabsTrigger>
          <TabsTrigger value="freshness">Freshness</TabsTrigger>
        </TabsList>

        <TabsContent value="status">
          <StatusPanel />
        </TabsContent>
        <TabsContent value="importance">
          <ImportancePanel />
        </TabsContent>
        <TabsContent value="freshness">
          <FreshnessPanel />
        </TabsContent>
      </Tabs>
    </div>
  );
}
