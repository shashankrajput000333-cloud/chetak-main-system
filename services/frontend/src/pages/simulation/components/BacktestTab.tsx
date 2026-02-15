import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { BarChart3 } from "lucide-react";
import { Button, Card, Input, Select } from "@/components/ui";
import { strategiesApi, simulationApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";
import type { BacktestResult } from "@/lib/types";
import EquityCurve from "@/components/charts/EquityCurve";

export default function BacktestTab() {
  const queryClient = useQueryClient();
  const [strategyId, setStrategyId] = useState("");
  const [symbols, setSymbols] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [initialCapital, setInitialCapital] = useState("100000");
  const [result, setResult] = useState<BacktestResult | null>(null);

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });

  const runBacktestMutation = useMutation({
    mutationFn: (data: Record<string, unknown>) => simulationApi.runBacktest(data),
    onSuccess: (res) => {
      const data = res?.data;
      if (data) {
        setResult(data as BacktestResult);
      }
      queryClient.invalidateQueries({ queryKey: ["backtest"] });
    },
  });

  const strategies: Strategy[] = strategiesRes?.data ?? [];
  const strategyOptions = strategies.map((s) => ({
    value: s.strategy_id ?? s.id,
    label: s.name,
  }));

  const handleRunBacktest = () => {
    runBacktestMutation.mutate({
      strategy_id: strategyId,
      symbols: symbols.split(",").map((s) => s.trim()).filter(Boolean),
      start_date: startDate,
      end_date: endDate,
      initial_capital: parseFloat(initialCapital) || 100000,
    });
  };

  const metricsRows = result
    ? [
        { label: "Sharpe Ratio", value: result.sharpe_ratio?.toFixed(2) ?? "—" },
        { label: "Max Drawdown %", value: result.max_drawdown != null ? `${result.max_drawdown.toFixed(2)}%` : "—" },
        { label: "Win Rate %", value: result.win_rate != null ? `${result.win_rate.toFixed(2)}%` : "—" },
        { label: "Total Trades", value: result.num_trades ?? "—" },
        {
          label: "Net P&L",
          value: result.total_return != null ? (
            <span className={result.total_return >= 0 ? "text-emerald-500" : "text-red-500"}>
              ₹{result.total_return.toFixed(2)}
            </span>
          ) : (
            "—"
          ),
        },
      ]
    : [];

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <Card title="Configuration">
        <div className="space-y-4">
          <Select
            label="Strategy"
            options={[{ value: "", label: "Select strategy" }, ...strategyOptions]}
            value={strategyId}
            onChange={(e) => setStrategyId(e.target.value)}
          />
          <Input
            label="Symbols (comma-separated)"
            placeholder="RELIANCE, TCS, INFY"
            value={symbols}
            onChange={(e) => setSymbols(e.target.value)}
          />
          <div className="grid grid-cols-2 gap-4">
            <Input
              label="Start date"
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
            />
            <Input
              label="End date"
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
            />
          </div>
          <Input
            label="Initial capital"
            type="number"
            value={initialCapital}
            onChange={(e) => setInitialCapital(e.target.value)}
          />
          <Button
            variant="primary"
            className="w-full"
            loading={runBacktestMutation.isPending}
            onClick={handleRunBacktest}
          >
            Run Backtest
          </Button>
        </div>
      </Card>

      <Card title="Results">
        {!result ? (
          <div className="flex flex-col items-center justify-center py-16 text-center">
            <BarChart3 className="mb-4 h-16 w-16 text-slate-500" />
            <p className="text-slate-400">Run a backtest to see results</p>
          </div>
        ) : (
          <>
            <div className="mb-4">
              {result.equity_curve && result.equity_curve.length > 0 ? (
                <EquityCurve
                  data={result.equity_curve.map((pt) => ({
                    time: pt.timestamp.slice(0, 10),
                    value: pt.equity,
                  }))}
                  height={220}
                />
              ) : (
                <div className="flex h-48 items-center justify-center rounded-lg border border-slate-700/50 bg-surface-900/50">
                  <BarChart3 className="h-8 w-8 text-slate-600" />
                  <span className="ml-2 text-sm text-slate-500">
                    No equity curve data in results
                  </span>
                </div>
              )}
            </div>
            <div className="overflow-hidden rounded-lg border border-slate-700/50">
              <table className="w-full text-sm">
                <tbody className="divide-y divide-slate-700/50">
                  {metricsRows.map((row) => (
                    <tr key={row.label}>
                      <td className="px-4 py-2 text-slate-400">{row.label}</td>
                      <td className="px-4 py-2 font-mono-price text-slate-200">
                        {row.value}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Card>
    </div>
  );
}
