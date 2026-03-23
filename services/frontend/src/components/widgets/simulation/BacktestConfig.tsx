import { useCallback } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { useStrategies } from "@/hooks/queries/useStrategies";
import { useInstruments } from "@/hooks/queries/useInstruments";
import { useRunBacktest, useRunBatchBacktest } from "@/hooks/queries/useBacktest";
import { useSimulationStore } from "./useSimulationStore";
import type { BacktestResult, BatchBacktestResult } from "./types";

const TIMEFRAMES = [
  { value: "1m", label: "1m" },
  { value: "5m", label: "5m" },
  { value: "15m", label: "15m" },
  { value: "1h", label: "1h" },
  { value: "1d", label: "1d" },
] as const;

interface StrategyItem {
  id: string;
  name: string;
  strategy_type?: string;
}

interface InstrumentItem {
  symbol: string;
  name?: string;
}

/**
 * BacktestConfig -- Configuration panel for running backtests.
 * Strategy selector, symbol search, date range, timeframe, run buttons.
 */
export function BacktestConfig() {
  const { data: strategiesData, isLoading: strategiesLoading } = useStrategies();
  const { data: instrumentsData, isLoading: instrumentsLoading } = useInstruments();

  const runBacktest = useRunBacktest();
  const runBatch = useRunBatchBacktest();

  const selectedStrategy = useSimulationStore((s) => s.selectedStrategy);
  const setSelectedStrategy = useSimulationStore((s) => s.setSelectedStrategy);
  const selectedSymbols = useSimulationStore((s) => s.selectedSymbols);
  const setSelectedSymbols = useSimulationStore((s) => s.setSelectedSymbols);
  const startDate = useSimulationStore((s) => s.startDate);
  const setStartDate = useSimulationStore((s) => s.setStartDate);
  const endDate = useSimulationStore((s) => s.endDate);
  const setEndDate = useSimulationStore((s) => s.setEndDate);
  const timeframe = useSimulationStore((s) => s.timeframe);
  const setTimeframe = useSimulationStore((s) => s.setTimeframe);
  const initialCapital = useSimulationStore((s) => s.initialCapital);
  const setInitialCapital = useSimulationStore((s) => s.setInitialCapital);
  const setBacktestResult = useSimulationStore((s) => s.setBacktestResult);
  const setBatchResult = useSimulationStore((s) => s.setBatchResult);
  const isRunning = useSimulationStore((s) => s.isRunning);
  const setIsRunning = useSimulationStore((s) => s.setIsRunning);

  const strategies = (strategiesData as StrategyItem[] | undefined) ?? [];
  const instruments = (instrumentsData as InstrumentItem[] | undefined) ?? [];

  const handleRunBacktest = useCallback(() => {
    setIsRunning(true);
    setBacktestResult(null);
    runBacktest.mutate(
      {
        strategy_type: selectedStrategy,
        symbols: selectedSymbols,
        start_date: startDate,
        end_date: endDate,
        initial_capital: initialCapital,
        timeframe,
      },
      {
        onSuccess: (data: BacktestResult) => {
          setBacktestResult(data);
          setIsRunning(false);
        },
        onError: () => {
          setIsRunning(false);
        },
      },
    );
  }, [
    runBacktest, selectedStrategy, selectedSymbols, startDate, endDate,
    initialCapital, timeframe, setBacktestResult, setIsRunning,
  ]);

  const handleScanUniverse = useCallback(() => {
    setIsRunning(true);
    setBatchResult(null);
    runBatch.mutate(
      {
        strategy_type: selectedStrategy,
        symbols: selectedSymbols,
        start_date: startDate,
        end_date: endDate,
        initial_capital: initialCapital,
        timeframe,
      },
      {
        onSuccess: (data: BatchBacktestResult) => {
          setBatchResult(data);
          setIsRunning(false);
        },
        onError: () => {
          setIsRunning(false);
        },
      },
    );
  }, [
    runBatch, selectedStrategy, selectedSymbols, startDate, endDate,
    initialCapital, timeframe, setBatchResult, setIsRunning,
  ]);

  const toggleSymbol = useCallback(
    (symbol: string) => {
      if (selectedSymbols.includes(symbol)) {
        setSelectedSymbols(selectedSymbols.filter((s) => s !== symbol));
      } else {
        setSelectedSymbols([...selectedSymbols, symbol]);
      }
    },
    [selectedSymbols, setSelectedSymbols],
  );

  return (
    <Card
      className={cn(
        "bg-[var(--color-surface-1)] border-[var(--color-surface-3)]",
      )}
      data-testid="backtest-config"
    >
      <CardHeader className="py-3 px-4 border-b border-[var(--color-surface-3)]">
        <CardTitle className="text-xs font-medium text-[var(--color-text-secondary)] uppercase tracking-wider">
          Backtest Configuration
        </CardTitle>
      </CardHeader>
      <CardContent className="p-4">
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {/* Strategy selector */}
          <div className="space-y-1.5">
            <Label
              htmlFor="sim-strategy"
              className="text-xs text-[var(--color-text-secondary)]"
            >
              Strategy
            </Label>
            {strategiesLoading ? (
              <Skeleton className="h-8 w-full bg-[var(--color-surface-2)]" />
            ) : (
              <select
                id="sim-strategy"
                data-testid="sim-strategy-select"
                value={selectedStrategy}
                onChange={(e) => setSelectedStrategy(e.target.value)}
                className={cn(
                  "w-full text-sm font-mono px-3 py-1.5 rounded-md",
                  "bg-[var(--color-surface-2)] text-[var(--color-text-primary)]",
                  "border border-[var(--color-surface-3)]",
                  "focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)]",
                )}
              >
                {strategies.map((s) => (
                  <option key={s.id} value={s.strategy_type ?? s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            )}
          </div>

          {/* Date range */}
          <div className="space-y-1.5">
            <Label className="text-xs text-[var(--color-text-secondary)]">
              Date Range
            </Label>
            <div className="flex gap-2">
              <Input
                type="date"
                data-testid="sim-start-date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className={cn(
                  "text-xs font-mono h-8",
                  "bg-[var(--color-surface-2)] text-[var(--color-text-primary)]",
                  "border-[var(--color-surface-3)]",
                )}
              />
              <Input
                type="date"
                data-testid="sim-end-date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
                className={cn(
                  "text-xs font-mono h-8",
                  "bg-[var(--color-surface-2)] text-[var(--color-text-primary)]",
                  "border-[var(--color-surface-3)]",
                )}
              />
            </div>
          </div>

          {/* Timeframe selector */}
          <div className="space-y-1.5">
            <Label className="text-xs text-[var(--color-text-secondary)]">
              Timeframe
            </Label>
            <div className="flex gap-1" data-testid="sim-timeframe-group">
              {TIMEFRAMES.map((tf) => (
                <button
                  key={tf.value}
                  onClick={() => setTimeframe(tf.value)}
                  className={cn(
                    "px-2 py-1 text-xs font-mono rounded-md transition-colors",
                    timeframe === tf.value
                      ? "bg-[var(--color-primary)] text-white"
                      : "bg-[var(--color-surface-2)] text-[var(--color-text-secondary)] hover:bg-[var(--color-surface-3)]",
                  )}
                >
                  {tf.label}
                </button>
              ))}
            </div>
          </div>

          {/* Capital */}
          <div className="space-y-1.5">
            <Label
              htmlFor="sim-capital"
              className="text-xs text-[var(--color-text-secondary)]"
            >
              Initial Capital
            </Label>
            <Input
              id="sim-capital"
              type="number"
              data-testid="sim-capital"
              value={initialCapital}
              onChange={(e) => setInitialCapital(Number(e.target.value))}
              className={cn(
                "text-sm font-mono h-8",
                "bg-[var(--color-surface-2)] text-[var(--color-text-primary)]",
                "border-[var(--color-surface-3)]",
              )}
            />
          </div>
        </div>

        {/* Symbol selector */}
        <div className="mt-3 space-y-1.5">
          <Label className="text-xs text-[var(--color-text-secondary)]">
            Symbols ({selectedSymbols.length} selected)
          </Label>
          {instrumentsLoading ? (
            <Skeleton className="h-8 w-full bg-[var(--color-surface-2)]" />
          ) : (
            <div
              className="flex flex-wrap gap-1 max-h-20 overflow-y-auto"
              data-testid="sim-symbol-list"
            >
              {instruments.slice(0, 50).map((inst) => (
                <Badge
                  key={inst.symbol}
                  variant={selectedSymbols.includes(inst.symbol) ? "default" : "outline"}
                  className={cn(
                    "cursor-pointer text-[10px] font-mono",
                    selectedSymbols.includes(inst.symbol)
                      ? "bg-[var(--color-primary)] text-white"
                      : "text-[var(--color-text-muted)] border-[var(--color-surface-3)]",
                  )}
                  onClick={() => toggleSymbol(inst.symbol)}
                >
                  {inst.symbol.replace("NSE:", "")}
                </Badge>
              ))}
            </div>
          )}
        </div>

        {/* Action buttons */}
        <div className="mt-4 flex gap-3">
          <Button
            data-testid="sim-run-backtest"
            onClick={handleRunBacktest}
            disabled={isRunning || selectedSymbols.length === 0}
            className="bg-[var(--color-primary)] hover:bg-[var(--color-primary)]/80 text-white text-xs"
          >
            {isRunning ? "Running..." : "Run Backtest"}
          </Button>
          <Button
            data-testid="sim-scan-universe"
            variant="outline"
            onClick={handleScanUniverse}
            disabled={isRunning}
            className="text-xs border-[var(--color-surface-3)] text-[var(--color-text-secondary)]"
          >
            Scan Universe
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
