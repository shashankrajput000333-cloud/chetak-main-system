/**
 * StrategyPreview — Card displaying a parsed/compiled strategy.
 *
 * Shows: type badge, name, parameters, regime affinity bars,
 * indicator badges, and CTA buttons for backtest/save.
 */
import { useState, useCallback } from "react";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { REGIME_CONFIG } from "@/lib/constants";
import { formatPercent } from "@/lib/formatters";
import { useBuilderStore } from "./useBuilderStore";

/** Regime keys in display order */
const REGIME_KEYS = ["TRENDING_UP", "TRENDING_DOWN", "LOW_VOL", "HIGH_VOL", "CRISIS"] as const;

export function StrategyPreview() {
  const parsedStrategy = useBuilderStore((s) => s.parsedStrategy);
  const isBacktesting = useBuilderStore((s) => s.isBacktesting);
  const setIsBacktesting = useBuilderStore((s) => s.setIsBacktesting);
  const setBacktestResult = useBuilderStore((s) => s.setBacktestResult);

  const [editableName, setEditableName] = useState("");

  // Sync name when strategy changes
  const displayName = editableName || parsedStrategy?.name || "";

  const handleBacktest = useCallback(() => {
    if (!parsedStrategy) return;
    setIsBacktesting(true);

    // Simulate backtest initiation — in production this calls the backtest API
    setBacktestResult({
      taskId: `bt_${Date.now()}`,
      status: "running",
      progress: 0,
      totalSymbols: 202,
      completedSymbols: 0,
      results: [],
    });
  }, [parsedStrategy, setIsBacktesting, setBacktestResult]);

  if (!parsedStrategy) {
    return (
      <Card
        className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)] border-dashed"
        data-testid="strategy-preview-empty"
      >
        <CardContent className="py-12 flex flex-col items-center justify-center text-center">
          <div className="text-sm text-[var(--color-text-muted)]">
            Describe a strategy or build one visually to see the preview here.
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card
      className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
      data-testid="strategy-preview"
    >
      <CardHeader className="pb-3">
        <div className="flex items-center gap-2">
          <CardTitle className="text-sm text-[var(--color-text-primary)]">
            Strategy Preview
          </CardTitle>
          <Badge
            variant="secondary"
            className="text-[10px] font-mono"
            data-testid="strategy-type-badge"
          >
            {parsedStrategy.type}
          </Badge>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {/* Editable name */}
        <div>
          <label className="text-xs text-[var(--color-text-secondary)] mb-1 block">
            Strategy Name
          </label>
          <Input
            value={displayName}
            onChange={(e) => setEditableName(e.target.value)}
            className="bg-[var(--color-surface-2)] border-[var(--color-surface-3)] text-sm"
            placeholder="Enter strategy name..."
            data-testid="strategy-name-input"
          />
        </div>

        {/* Parameters */}
        {Object.keys(parsedStrategy.params).length > 0 && (
          <div>
            <label className="text-xs text-[var(--color-text-secondary)] mb-2 block">
              Parameters
            </label>
            <div className="grid grid-cols-2 gap-2">
              {Object.entries(parsedStrategy.params).map(([key, value]) => (
                <div
                  key={key}
                  className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded bg-[var(--color-surface-2)] border border-[var(--color-surface-3)]"
                >
                  <span className="text-[11px] text-[var(--color-text-secondary)] truncate">
                    {key.replace(/_/g, " ")}
                  </span>
                  <span className="text-[11px] font-mono text-[var(--color-text-primary)]">
                    {String(value)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Regime Affinity */}
        <div>
          <label className="text-xs text-[var(--color-text-secondary)] mb-2 block">
            Regime Affinity
          </label>
          <div className="space-y-1.5">
            {REGIME_KEYS.map((regime) => {
              const config = REGIME_CONFIG[regime];
              const affinity = parsedStrategy.regimeAffinity[regime] ?? 0;
              return (
                <div key={regime} className="flex items-center gap-2">
                  <span className="text-[10px] text-[var(--color-text-secondary)] w-20 truncate">
                    {config?.label ?? regime}
                  </span>
                  <div className="flex-1 h-2 rounded-full bg-[var(--color-surface-3)] overflow-hidden">
                    <div
                      className="h-full rounded-full transition-all duration-300"
                      style={{
                        width: `${affinity * 100}%`,
                        backgroundColor: config?.color ?? "#8888a0",
                      }}
                      data-testid={`regime-bar-${regime}`}
                    />
                  </div>
                  <span className="text-[10px] font-mono text-[var(--color-text-muted)] w-10 text-right">
                    {formatPercent(affinity * 100)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Indicators */}
        {parsedStrategy.indicators.length > 0 && (
          <div>
            <label className="text-xs text-[var(--color-text-secondary)] mb-2 block">
              Indicators
            </label>
            <div className="flex flex-wrap gap-1.5">
              {parsedStrategy.indicators.map((ind) => (
                <Badge
                  key={ind}
                  variant="outline"
                  className={cn(
                    "text-[10px] font-mono",
                    "border-[var(--color-info)] text-[var(--color-info)]",
                  )}
                  data-testid={`indicator-badge-${ind}`}
                >
                  {ind}
                </Badge>
              ))}
            </div>
          </div>
        )}
      </CardContent>

      <CardFooter className="flex gap-2 pt-0">
        <Button
          onClick={handleBacktest}
          disabled={isBacktesting}
          data-testid="backtest-cta-btn"
        >
          {isBacktesting ? "Running..." : "Backtest Across Universe"}
        </Button>
        <Button
          variant="outline"
          data-testid="save-draft-btn"
        >
          Save as Draft
        </Button>
      </CardFooter>
    </Card>
  );
}
