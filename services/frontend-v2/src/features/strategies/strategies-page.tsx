import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Plus, Search, Brain } from "lucide-react";
import { useTradingStore } from "@/stores/trading.store";
import { strategiesApi } from "@/api/endpoints/strategies";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { StrategyCard } from "./components/strategy-card";
import { StrategyForm } from "./components/strategy-form";

export default function StrategiesPage() {
  const [formOpen, setFormOpen] = useState(false);
  const [search, setSearch] = useState("");

  const { data: strategies, isLoading } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list().then((r) => r.data),
  });

  const strategyStatuses = useTradingStore((s) => s.strategyStatuses);

  const filtered = useMemo(() => {
    if (!strategies) return [];
    if (!search.trim()) return strategies;
    const query = search.toLowerCase();
    return strategies.filter(
      (s) =>
        s.name.toLowerCase().includes(query) ||
        (s.strategy_type || s.type || "").toLowerCase().includes(query) ||
        s.symbols.some((sym) => sym.toLowerCase().includes(query)),
    );
  }, [strategies, search]);

  const totalCount = strategies?.length ?? 0;
  const activeCount = strategies?.filter((s) => s.enabled ?? s.is_active).length ?? 0;
  const pausedCount = totalCount - activeCount;

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          Strategies
        </h1>
        <Button size="sm" onClick={() => setFormOpen(true)}>
          <Plus size={16} />
          New Strategy
        </Button>
      </div>

      {/* Summary strip */}
      <div className="flex items-center gap-4 text-xs text-[var(--color-text-secondary)]">
        <span>
          Total: <strong className="text-[var(--color-text-primary)]">{totalCount}</strong>
        </span>
        <span>
          Active: <strong className="text-[var(--color-profit)]">{activeCount}</strong>
        </span>
        <span>
          Paused: <strong className="text-[var(--color-text-muted)]">{pausedCount}</strong>
        </span>
      </div>

      {/* Search */}
      <div className="relative">
        <Search
          size={14}
          className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--color-text-muted)]"
        />
        <Input
          placeholder="Search by name, type, or symbol..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="pl-8 h-8 text-sm"
        />
      </div>

      {/* Grid */}
      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-[160px] rounded-xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<Brain size={32} />}
          title={search ? "No matching strategies" : "No strategies configured"}
          description={
            search
              ? "Try adjusting your search terms."
              : "Create your first strategy to start trading."
          }
          action={
            !search ? (
              <Button size="sm" onClick={() => setFormOpen(true)}>
                <Plus size={16} />
                New Strategy
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {filtered.map((strategy) => (
            <StrategyCard
              key={strategy.id}
              strategy={strategy}
              status={strategyStatuses.get(strategy.strategy_id ?? strategy.id)}
            />
          ))}
        </div>
      )}

      {/* Create form dialog */}
      <StrategyForm open={formOpen} onOpenChange={setFormOpen} />
    </div>
  );
}
