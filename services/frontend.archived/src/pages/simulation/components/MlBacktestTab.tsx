import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { BrainCircuit, Loader2 } from "lucide-react";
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
import type { Strategy } from "@/lib/types";
import EquityCurve from "@/components/charts/EquityCurve";

const MODEL_TYPES = [
  { value: "xgboost", label: "XGBoost" },
  { value: "lightgbm", label: "LightGBM" },
  { value: "catboost", label: "CatBoost" },
  { value: "linear", label: "Linear (Baseline)" },
  { value: "auto", label: "Auto (Best Model)" },
];

interface MlBacktestResult {
  metrics?: {
    ml_sharpe?: number;
    baseline_sharpe?: number;
    ml_pnl?: number;
    baseline_pnl?: number;
    ml_win_rate?: number;
    baseline_win_rate?: number;
    improvement_pct?: number;
  };
  equity_curve?: { timestamp: string; equity: number }[];
}

export default function MlBacktestTab() {
  const [strategyId, setStrategyId] = useState("");
  const [symbols, setSymbols] = useState("");
  const [modelType, setModelType] = useState("auto");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");
  const [capital, setCapital] = useState("100000");
  const [result, setResult] = useState<MlBacktestResult | null>(null);

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });
  const strategies: Strategy[] = strategiesRes?.data ?? [];

  const mutation = useMutation({
    mutationFn: (data: Record<string, unknown>) =>
      simulationApi.runMlBacktest(data),
    onSuccess: (res) => {
      if (res?.data) setResult(res.data as MlBacktestResult);
    },
  });

  const handleRun = () => {
    mutation.mutate({
      strategy_name: strategyId,
      symbols: symbols
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      model_type: modelType,
      start_date: startDate,
      end_date: endDate,
      initial_capital: parseFloat(capital) || 100000,
    });
  };

  const m = result?.metrics;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">
            ML Backtest Configuration
          </CardTitle>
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
                  <SelectItem
                    key={s.strategy_id ?? s.id}
                    value={s.type ?? s.strategy_type ?? s.name}
                  >
                    {s.name}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label>Model Type</Label>
            <Select value={modelType} onValueChange={setModelType}>
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {MODEL_TYPES.map((m) => (
                  <SelectItem key={m.value} value={m.value}>
                    {m.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ml-symbols">Symbols (comma-separated)</Label>
            <Input
              id="ml-symbols"
              placeholder="RELIANCE, TCS"
              value={symbols}
              onChange={(e) => setSymbols(e.target.value)}
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1.5">
              <Label htmlFor="ml-start">Start Date</Label>
              <Input
                id="ml-start"
                type="date"
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="ml-end">End Date</Label>
              <Input
                id="ml-end"
                type="date"
                value={endDate}
                onChange={(e) => setEndDate(e.target.value)}
              />
            </div>
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="ml-capital">Initial Capital</Label>
            <Input
              id="ml-capital"
              type="number"
              value={capital}
              onChange={(e) => setCapital(e.target.value)}
            />
          </div>
          <Button
            className="w-full"
            onClick={handleRun}
            disabled={mutation.isPending}
          >
            {mutation.isPending && (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            )}
            Run ML Backtest
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">
            ML vs Baseline Results
          </CardTitle>
        </CardHeader>
        <CardContent>
          {!result ? (
            <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
              <BrainCircuit className="mb-4 h-12 w-12 opacity-40" />
              <p className="text-sm">
                Run ML backtest to compare enhanced vs baseline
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
                <>
                  <div className="divide-y divide-border rounded-lg border">
                    <div className="grid grid-cols-3 gap-2 px-4 py-2 text-xs font-medium text-muted-foreground">
                      <span>Metric</span>
                      <span>ML-Enhanced</span>
                      <span>Baseline</span>
                    </div>
                    {[
                      {
                        label: "Sharpe",
                        ml: m.ml_sharpe?.toFixed(2),
                        base: m.baseline_sharpe?.toFixed(2),
                      },
                      {
                        label: "P&L",
                        ml:
                          m.ml_pnl != null
                            ? `₹${m.ml_pnl.toFixed(0)}`
                            : "—",
                        base:
                          m.baseline_pnl != null
                            ? `₹${m.baseline_pnl.toFixed(0)}`
                            : "—",
                      },
                      {
                        label: "Win Rate",
                        ml:
                          m.ml_win_rate != null
                            ? `${m.ml_win_rate.toFixed(1)}%`
                            : "—",
                        base:
                          m.baseline_win_rate != null
                            ? `${m.baseline_win_rate.toFixed(1)}%`
                            : "—",
                      },
                    ].map((row) => (
                      <div
                        key={row.label}
                        className="grid grid-cols-3 gap-2 px-4 py-2 text-sm"
                      >
                        <span className="text-muted-foreground">
                          {row.label}
                        </span>
                        <span className="font-mono tabular-nums">
                          {row.ml ?? "—"}
                        </span>
                        <span className="font-mono tabular-nums text-muted-foreground">
                          {row.base ?? "—"}
                        </span>
                      </div>
                    ))}
                  </div>
                  {m.improvement_pct != null && (
                    <div
                      className={cn(
                        "text-center text-sm font-medium",
                        m.improvement_pct >= 0
                          ? "text-emerald-500"
                          : "text-red-500",
                      )}
                    >
                      ML {m.improvement_pct >= 0 ? "improves" : "underperforms"}{" "}
                      by {Math.abs(m.improvement_pct).toFixed(1)}%
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
