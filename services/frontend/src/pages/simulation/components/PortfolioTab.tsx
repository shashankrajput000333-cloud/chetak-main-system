import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { BarChart3, Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Checkbox } from "@/components/ui/checkbox";
import { strategiesApi, simulationApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";
import EquityCurve from "@/components/charts/EquityCurve";

interface PortfolioResult {
  combined_metrics?: {
    sharpe_ratio?: number;
    max_drawdown?: number;
    total_pnl?: number;
    correlation_matrix?: Record<string, Record<string, number>>;
  };
  equity_curve?: { timestamp: string; equity: number }[];
  per_strategy?: Record<
    string,
    { sharpe_ratio?: number; total_pnl?: number; win_rate?: number }
  >;
}

export default function PortfolioTab() {
  const [selectedStrategies, setSelectedStrategies] = useState<string[]>([]);
  const [symbols, setSymbols] = useState("");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [capital, setCapital] = useState("500000");
  const [result, setResult] = useState<PortfolioResult | null>(null);

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });
  const strategies: Strategy[] = strategiesRes?.data ?? [];

  const mutation = useMutation({
    mutationFn: (data: Record<string, unknown>) =>
      simulationApi.runPortfolioBacktest(data),
    onSuccess: (res) => {
      if (res?.data) setResult(res.data as PortfolioResult);
    },
  });

  const toggleStrategy = (name: string) => {
    setSelectedStrategies((prev) =>
      prev.includes(name) ? prev.filter((s) => s !== name) : [...prev, name],
    );
  };

  const handleRun = () => {
    mutation.mutate({
      strategies: selectedStrategies,
      symbols: symbols
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      start_date: startDate,
      end_date: endDate,
      initial_capital: parseFloat(capital) || 500000,
    });
  };

  const m = result?.combined_metrics;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">
            Portfolio Configuration
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label>Strategies (select multiple)</Label>
            <div className="grid grid-cols-2 gap-2 max-h-48 overflow-auto rounded-md border p-3">
              {strategies.map((s) => {
                const name = s.type ?? s.strategy_type ?? s.name;
                return (
                  <label
                    key={name}
                    className="flex items-center gap-2 text-sm cursor-pointer"
                  >
                    <Checkbox
                      checked={selectedStrategies.includes(name)}
                      onCheckedChange={() => toggleStrategy(name)}
                    />
                    {s.name}
                  </label>
                );
              })}
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="pf-symbols">Symbols (comma-separated)</Label>
            <Input
              id="pf-symbols"
              placeholder="RELIANCE, TCS, INFY"
              value={symbols}
              onChange={(e) => setSymbols(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="pf-start">Start Date</Label>
              <Input
                id="pf-start"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="pf-end">End Date</Label>
              <Input
                id="pf-end"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="pf-capital">Initial Capital</Label>
            <Input
              id="pf-capital"
              type="number"
              value={capital}
              onChange={(e) => setCapital(e.target.value)}
            />
          </div>
          <Button
            className="w-full"
            onClick={handleRun}
            disabled={mutation.isPending || selectedStrategies.length === 0}
          >
            {mutation.isPending && (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            )}
            Run Portfolio Backtest
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">
            Portfolio Results
          </CardTitle>
        </CardHeader>
        <CardContent>
          {!result ? (
            <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
              <BarChart3 className="mb-4 h-12 w-12 opacity-40" />
              <p className="text-sm">
                Select strategies and run a portfolio backtest
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              {result.equity_curve && result.equity_curve.length > 0 && (
                <EquityCurve
                  data={result.equity_curve.map((pt) => ({
                    time: pt.timestamp.slice(0, 10),
                    value: pt.equity,
                  }))}
                  height={220}
                />
              )}
              {m && (
                <div className="divide-y divide-border rounded-lg border">
                  {[
                    {
                      label: "Combined Sharpe",
                      value: m.sharpe_ratio?.toFixed(2) ?? "—",
                    },
                    {
                      label: "Max Drawdown",
                      value:
                        m.max_drawdown != null
                          ? `${m.max_drawdown.toFixed(2)}%`
                          : "—",
                    },
                    {
                      label: "Net P&L",
                      value:
                        m.total_pnl != null
                          ? `₹${m.total_pnl.toFixed(2)}`
                          : "—",
                    },
                  ].map((row) => (
                    <div
                      key={row.label}
                      className="flex justify-between px-4 py-2 text-sm"
                    >
                      <span className="text-muted-foreground">{row.label}</span>
                      <span className="font-mono tabular-nums">
                        {row.value}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
