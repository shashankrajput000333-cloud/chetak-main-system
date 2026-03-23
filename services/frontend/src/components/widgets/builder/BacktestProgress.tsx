/**
 * BacktestProgress — Shows batch backtest progress and results.
 *
 * After clicking "Backtest Across Universe":
 * - Progress bar with symbol count
 * - Polls for completion status
 * - On complete: top 10 performers table
 * - Deploy button for top performers
 */
import { useEffect, useRef, useCallback } from "react";
import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { formatPercent, formatINR } from "@/lib/formatters";
import { useBuilderStore } from "./useBuilderStore";
import api from "@/api/client";
import type { BacktestBatchResult, BacktestSymbolResult } from "./types";

export function BacktestProgress() {
  const backtestResult = useBuilderStore((s) => s.backtestResult);
  const setBacktestResult = useBuilderStore((s) => s.setBacktestResult);
  const setIsBacktesting = useBuilderStore((s) => s.setIsBacktesting);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Poll for backtest progress
  useEffect(() => {
    if (!backtestResult?.taskId || backtestResult.status === "complete" || backtestResult.status === "error") {
      return;
    }

    pollRef.current = setInterval(async () => {
      try {
        const res = await api.get<BacktestBatchResult>(
          `/backtest/batch/${backtestResult.taskId}`,
        );
        setBacktestResult(res.data);
        if (res.data.status === "complete" || res.data.status === "error") {
          setIsBacktesting(false);
          if (pollRef.current) {
            clearInterval(pollRef.current);
            pollRef.current = null;
          }
        }
      } catch {
        // Polling failure is non-fatal — will retry on next interval
      }
    }, 3000);

    return () => {
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [backtestResult?.taskId, backtestResult?.status, setBacktestResult, setIsBacktesting]);

  const handleDeploy = useCallback(async () => {
    if (!backtestResult?.results) return;
    // In production: calls strategy deployment API for top 3
    const top3 = backtestResult.results.slice(0, 3);
    try {
      for (const result of top3) {
        await api.post("/strategies/deploy", {
          symbol: result.symbol,
          mode: "paper",
        });
      }
    } catch {
      // Error handled by global interceptor
    }
  }, [backtestResult]);

  if (!backtestResult) {
    return null;
  }

  const progressPct =
    backtestResult.totalSymbols > 0
      ? (backtestResult.completedSymbols / backtestResult.totalSymbols) * 100
      : 0;

  const isRunning = backtestResult.status === "running" || backtestResult.status === "pending";
  const isComplete = backtestResult.status === "complete";
  const isError = backtestResult.status === "error";

  // Sort results by Sharpe ratio (descending)
  const sortedResults = [...(backtestResult.results ?? [])].sort(
    (a, b) => b.sharpe - a.sharpe,
  );
  const top10 = sortedResults.slice(0, 10);

  return (
    <Card
      className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
      data-testid="backtest-progress"
    >
      <CardHeader className="pb-3">
        <div className="flex items-center gap-2">
          <CardTitle className="text-sm text-[var(--color-text-primary)]">
            Backtest Progress
          </CardTitle>
          <Badge
            variant={isComplete ? "default" : isError ? "destructive" : "secondary"}
            className="text-[10px]"
            data-testid="backtest-status-badge"
          >
            {backtestResult.status}
          </Badge>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {/* Progress bar */}
        {isRunning && (
          <div data-testid="backtest-progress-bar">
            <div className="flex items-center justify-between mb-1.5">
              <span className="text-xs text-[var(--color-text-secondary)]">
                Testing {backtestResult.completedSymbols}/{backtestResult.totalSymbols} symbols...
              </span>
              <span className="text-xs font-mono text-[var(--color-text-muted)]">
                {formatPercent(progressPct)}
              </span>
            </div>
            <div className="h-2 rounded-full bg-[var(--color-surface-3)] overflow-hidden">
              <div
                className="h-full rounded-full bg-[var(--color-primary)] transition-all duration-500"
                style={{ width: `${progressPct}%` }}
              />
            </div>
          </div>
        )}

        {/* Error */}
        {isError && (
          <div
            className="p-3 rounded-lg bg-[var(--color-loss-bg)] text-sm text-[var(--color-loss)]"
            data-testid="backtest-error"
          >
            {backtestResult.error ?? "Backtest failed. Please try again."}
          </div>
        )}

        {/* Results table */}
        {isComplete && top10.length > 0 && (
          <div data-testid="backtest-results-table">
            <div className="text-xs text-[var(--color-text-secondary)] mb-2">
              Top 10 Performers
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[var(--color-surface-3)]">
                    <th className="py-1.5 text-left text-[var(--color-text-muted)] font-medium">#</th>
                    <th className="py-1.5 text-left text-[var(--color-text-muted)] font-medium">Symbol</th>
                    <th className="py-1.5 text-right text-[var(--color-text-muted)] font-medium">Sharpe</th>
                    <th className="py-1.5 text-right text-[var(--color-text-muted)] font-medium">DSR</th>
                    <th className="py-1.5 text-right text-[var(--color-text-muted)] font-medium">Win Rate</th>
                    <th className="py-1.5 text-right text-[var(--color-text-muted)] font-medium">P&L</th>
                  </tr>
                </thead>
                <tbody>
                  {top10.map((result: BacktestSymbolResult, idx: number) => (
                    <tr
                      key={result.symbol}
                      className={cn(
                        "border-b border-[var(--color-surface-3)] last:border-0",
                        "hover:bg-[rgba(255,255,255,0.03)] transition-colors duration-100",
                      )}
                    >
                      <td className="py-1.5 text-[var(--color-text-muted)] font-mono">
                        {idx + 1}
                      </td>
                      <td className="py-1.5 text-[var(--color-text-primary)] font-mono">
                        {result.symbol}
                      </td>
                      <td className="py-1.5 text-right font-mono text-[var(--color-text-primary)]">
                        {result.sharpe.toFixed(2)}
                      </td>
                      <td className="py-1.5 text-right font-mono text-[var(--color-text-primary)]">
                        {result.dsr.toFixed(2)}
                      </td>
                      <td className="py-1.5 text-right font-mono text-[var(--color-text-primary)]">
                        {formatPercent(result.winRate)}
                      </td>
                      <td
                        className={cn(
                          "py-1.5 text-right font-mono",
                          result.pnl >= 0 ? "text-[var(--color-profit)]" : "text-[var(--color-loss)]",
                        )}
                      >
                        {formatINR(result.pnl)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Complete but no results */}
        {isComplete && top10.length === 0 && (
          <div className="py-6 text-center text-sm text-[var(--color-text-muted)]">
            No results yet. The backtest may still be processing.
          </div>
        )}
      </CardContent>

      {/* Deploy button */}
      {isComplete && top10.length > 0 && (
        <CardFooter className="pt-0">
          <Button onClick={handleDeploy} data-testid="deploy-btn">
            Deploy Top 3 (Paper)
          </Button>
        </CardFooter>
      )}
    </Card>
  );
}
