import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle, Loader2 } from "lucide-react";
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
import { strategiesApi, simulationApi } from "@/lib/api";
import type { Strategy } from "@/lib/types";

const STRESS_SCENARIOS = [
  { value: "covid_2020", label: "COVID Crash (Mar 2020)" },
  { value: "crisis_2008", label: "Global Financial Crisis (2008)" },
  { value: "flash_crash", label: "Flash Crash" },
  { value: "custom", label: "Custom Scenario" },
];

interface StressResult {
  scenario: string;
  metrics?: {
    max_drawdown?: number;
    var_95?: number;
    var_99?: number;
    expected_shortfall?: number;
    recovery_days?: number;
    worst_day_pnl?: number;
  };
}

export default function StressTab() {
  const [scenario, setScenario] = useState("");
  const [strategyId, setStrategyId] = useState("");
  const [symbols, setSymbols] = useState("");
  const [capital, setCapital] = useState("500000");
  const [result, setResult] = useState<StressResult | null>(null);

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });
  const strategies: Strategy[] = strategiesRes?.data ?? [];

  const mutation = useMutation({
    mutationFn: (data: Record<string, unknown>) =>
      simulationApi.runStressTest(data),
    onSuccess: (res) => {
      if (res?.data) setResult(res.data as StressResult);
    },
  });

  const handleRun = () => {
    mutation.mutate({
      scenario,
      strategy_name: strategyId,
      symbols: symbols
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean),
      initial_capital: parseFloat(capital) || 500000,
    });
  };

  const m = result?.metrics;

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">
            Stress Test Configuration
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="space-y-1.5">
            <Label>Scenario</Label>
            <Select value={scenario} onValueChange={setScenario}>
              <SelectTrigger>
                <SelectValue placeholder="Select scenario" />
              </SelectTrigger>
              <SelectContent>
                {STRESS_SCENARIOS.map((s) => (
                  <SelectItem key={s.value} value={s.value}>
                    {s.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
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
            <Label htmlFor="st-symbols">Symbols (comma-separated)</Label>
            <Input
              id="st-symbols"
              placeholder="RELIANCE, TCS"
              value={symbols}
              onChange={(e) => setSymbols(e.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="st-capital">Initial Capital</Label>
            <Input
              id="st-capital"
              type="number"
              value={capital}
              onChange={(e) => setCapital(e.target.value)}
            />
          </div>
          <Button
            className="w-full"
            onClick={handleRun}
            disabled={mutation.isPending || !scenario}
          >
            {mutation.isPending && (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            )}
            Run Stress Test
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Stress Results</CardTitle>
        </CardHeader>
        <CardContent>
          {!result ? (
            <div className="flex flex-col items-center justify-center py-12 text-muted-foreground">
              <AlertTriangle className="mb-4 h-12 w-12 opacity-40" />
              <p className="text-sm">
                Select a crisis scenario and run stress test
              </p>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="text-sm font-medium">
                Scenario: {result.scenario}
              </div>
              {m && (
                <div className="divide-y divide-border rounded-lg border">
                  {[
                    {
                      label: "Max Drawdown",
                      value:
                        m.max_drawdown != null
                          ? `${m.max_drawdown.toFixed(2)}%`
                          : "—",
                    },
                    {
                      label: "VaR (95%)",
                      value:
                        m.var_95 != null ? `₹${m.var_95.toFixed(0)}` : "—",
                    },
                    {
                      label: "VaR (99%)",
                      value:
                        m.var_99 != null ? `₹${m.var_99.toFixed(0)}` : "—",
                    },
                    {
                      label: "Expected Shortfall",
                      value:
                        m.expected_shortfall != null
                          ? `₹${m.expected_shortfall.toFixed(0)}`
                          : "—",
                    },
                    {
                      label: "Worst Day P&L",
                      value:
                        m.worst_day_pnl != null
                          ? `₹${m.worst_day_pnl.toFixed(0)}`
                          : "—",
                    },
                    {
                      label: "Recovery Days",
                      value: String(m.recovery_days ?? "—"),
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
