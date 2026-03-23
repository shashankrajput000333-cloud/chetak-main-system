import { useMemo, useCallback } from "react";
import { ScrollArea } from "@/components/ui/scroll-area";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { cn } from "@/lib/utils";
import { useSimulationStore } from "./useSimulationStore";
import type { UniverseScanCell } from "./types";

/**
 * Interpolate color for Sharpe value: dark red < 0, yellow ~1, green > 2.
 */
function sharpeColor(sharpe: number): string {
  if (sharpe < 0) {
    const t = Math.max(0, Math.min(1, (sharpe + 2) / 2));
    return interpolate("#7f0000", "#ff1744", t);
  }
  if (sharpe < 1) {
    const t = sharpe;
    return interpolate("#ff1744", "#f59e0b", t);
  }
  if (sharpe < 2) {
    const t = sharpe - 1;
    return interpolate("#f59e0b", "#00c853", t);
  }
  return "#00c853";
}

function interpolate(c1: string, c2: string, t: number): string {
  const hex = (s: string) => parseInt(s, 16);
  const r1 = hex(c1.slice(1, 3)), g1 = hex(c1.slice(3, 5)), b1 = hex(c1.slice(5, 7));
  const r2 = hex(c2.slice(1, 3)), g2 = hex(c2.slice(3, 5)), b2 = hex(c2.slice(5, 7));
  const r = Math.round(r1 + (r2 - r1) * t);
  const g = Math.round(g1 + (g2 - g1) * t);
  const b = Math.round(b1 + (b2 - b1) * t);
  return `#${r.toString(16).padStart(2, "0")}${g.toString(16).padStart(2, "0")}${b.toString(16).padStart(2, "0")}`;
}

/**
 * UniverseHeatmap -- 202 symbols x strategies grid.
 * Cell color = Sharpe (dark red < 0, yellow ~1, green > 2). Scrollable.
 * Click cell to drill into that backtest.
 */
export function UniverseHeatmap() {
  const batchResult = useSimulationStore((s) => s.batchResult);
  const isRunning = useSimulationStore((s) => s.isRunning);

  const cells: UniverseScanCell[] = batchResult?.scan_results ?? [];
  const strategies = batchResult?.strategies ?? [];
  const symbols = batchResult?.symbols ?? [];

  // Build lookup: symbol:strategy -> sharpe
  const lookup = useMemo(() => {
    const map = new Map<string, number>();
    for (const c of cells) {
      map.set(`${c.symbol}:${c.strategy}`, c.sharpe);
    }
    return map;
  }, [cells]);

  const handleCellClick = useCallback((symbol: string, strategy: string) => {
    // Could drill into backtest - for now log
    const sharpe = lookup.get(`${symbol}:${strategy}`);
    if (sharpe !== undefined) {
      // Placeholder for drill-down action
    }
  }, [lookup]);

  return (
    <div className="p-3 h-full" data-testid="universe-heatmap-widget">
      <ChartWrapper
        isLoading={isRunning}
        isEmpty={cells.length === 0}
        heightClass="h-full"
        testId="universe-heatmap"
      >
        <ScrollArea className="h-full w-full">
          <div className="overflow-x-auto">
            <div
              className="grid gap-px min-w-max"
              style={{
                gridTemplateColumns: `120px repeat(${strategies.length}, 56px)`,
              }}
              role="grid"
              aria-label="Universe scan heatmap"
            >
              {/* Header row */}
              <div className="sticky left-0 bg-[var(--color-surface-1)] z-10" />
              {strategies.map((strat) => (
                <div
                  key={`h-${strat}`}
                  className="text-[8px] text-center text-[var(--color-text-muted)] font-mono px-1 truncate py-1"
                  title={strat}
                >
                  {strat.length > 8 ? strat.slice(0, 7) + "..." : strat}
                </div>
              ))}

              {/* Data rows */}
              {symbols.map((symbol) => (
                <>
                  <div
                    key={`y-${symbol}`}
                    className={cn(
                      "sticky left-0 bg-[var(--color-surface-1)] z-10",
                      "text-[9px] text-right text-[var(--color-text-muted)] font-mono pr-2",
                      "flex items-center justify-end py-0.5",
                    )}
                  >
                    {symbol.replace("NSE:", "")}
                  </div>
                  {strategies.map((strat) => {
                    const sharpe = lookup.get(`${symbol}:${strat}`);
                    const bg = sharpe !== undefined ? sharpeColor(sharpe) : "var(--color-surface-2)";
                    return (
                      <div
                        key={`${symbol}-${strat}`}
                        className={cn(
                          "flex items-center justify-center cursor-pointer",
                          "text-[8px] font-mono text-white/80",
                          "min-h-5 rounded-sm transition-opacity hover:opacity-80",
                        )}
                        style={{ backgroundColor: bg }}
                        title={`${symbol} / ${strat}: ${sharpe?.toFixed(2) ?? "N/A"}`}
                        role="gridcell"
                        onClick={() => handleCellClick(symbol, strat)}
                      >
                        {sharpe !== undefined ? sharpe.toFixed(1) : ""}
                      </div>
                    );
                  })}
                </>
              ))}
            </div>
          </div>
        </ScrollArea>
      </ChartWrapper>
    </div>
  );
}
