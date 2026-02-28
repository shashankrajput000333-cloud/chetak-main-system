import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { BarChart3, Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { strategiesApi, simulationApi } from "@/lib/api";
import type { Strategy, BacktestResult } from "@/lib/types";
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
      if (data) setResult(data as BacktestResult);
      queryClient.invalidateQueries({ queryKey: ["backtest"] });
    },
  });

  const strategies: Strategy[] = strategiesRes?.data ?? [];

  const handleRunBacktest = () => {
    runBacktestMutation.mutate({
      strategy_name: strategyId,
      symbols: symbols.split(",").map((s) => s.trim()).filter(Boolean),
      start_date: startDate,
      end_date: endDate,
      initial_capital: parseFloat(initialCapital) || 100000,
    });
  };

  const m = result?.metrics;
  const metrics = result
    ? [
        { label: "Sharpe Ratio", value: m?.sharpe_ratio?.toFixed(2) ?? "—" },
        { label: "Sortino Ratio", value: m?.sortino_ratio?.toFixed(2) ?? "—" },
        { label: "Max Drawdown %", value: m?.max_drawdown != null ? `${m.max_drawdown.toFixed(2)}%` : "—" },
        { label: "Win Rate %", value: m?.win_rate != null ? `${(m.win_rate * 100).toFixed(1)}%` : "—" },
        { label: "Total Trades", value: String(m?.total_trades ?? "—") },
        { label: "Profit Factor", value: m?.profit_factor?.toFixed(2) ?? "—" },
        { label: "Net P&L", value: m?.total_pnl != null ? `₹${m.total_pnl.toFixed(2)}` : "—", pnl: m?.total_pnl },
      ]
    : [];

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Configuration</CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label>Strategy</Label>
            <Select value={strategyId} onValueChange={setStrategyId}>
              <SelectTrigger>
                <SelectValue placeholder="Select strategy" />
              </SelectTrigger>
              <SelectContent>
                {strategies.map((s) => (
                  <SelectItem key={s.strategy_id ?? s.id} value={s.type ?? s.strategy_type ?? s.name}>
                    {s.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="bt-symbols">Symbols (comma-separated)</Label>
            <Input
              id="bt-symbols"
              placeholder="RELIANCE, TCS, INFY"
              value={symbols}
              onChange={(e) => setSymbols(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="bt-start">Start Date</Label>
              <Input id="bt-start" type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="bt-end">End Date</Label>
              <Input id="bt-end" type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="bt-capital">Initial Capital</Label>
            <Input id="bt-capital" type="number" value={initialCapital} onChange={(e) => setInitialCapital(e.target.value)} />
          </div>
          <Button className="w-full" onClick={handleRunBacktest} disabled={runBacktestMutation.isPending}>
            {runBacktestMutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
            Run Backtest
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Results</CardTitle>
        </CardHeader>
        <CardContent>
          {!result ? (
            <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
              <BarChart3 className="mb-4 h-12 w-12 opacity-40" />
              <p className="text-sm">Run a backtest to see results</p>
            </div>
          ) : (
            <div className="space-y-4">
              {result.equity_curve && result.equity_curve.length > 0 ? (
                <EquityCurve
                  data={result.equity_curve.map((pt) => ({
                    time: pt.timestamp.slice(0, 10),
                    value: pt.equity,
                  }))}
                  height={220}
                />
              ) : (
                <div className="flex h-48 items-center justify-center rounded-lg bg-muted/30 text-muted-foreground">
                  <BarChart3 className="mr-2 h-5 w-5 opacity-40" />
                  <span className="text-sm">No equity curve data</span>
                </div>
              )}
              <div className="divide-y divide-border rounded-lg border">
                {metrics.map((m) => (
                  <div key={m.label} className="flex items-center justify-between px-4 py-2 text-sm">
                    <span className="text-muted-foreground">{m.label}</span>
                    <span className={cn("font-mono tabular-nums", "pnl" in m && typeof m.pnl === "number" && (m.pnl >= 0 ? "text-profit" : "text-loss"))}>
                      {m.value}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
