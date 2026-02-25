import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Dice1 as Dice, Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import { monteCarloApi } from "@/api/endpoints/monteCarlo";
import type { MonteCarloRequest, MonteCarloResponse } from "@/api/endpoints/monteCarlo";

const CONFIG_FIELDS: { key: keyof Omit<MonteCarloRequest, "trade_pnls">; label: string }[] = [
  { key: "num_simulations", label: "Simulations" },
  { key: "initial_capital", label: "Initial Capital (₹)" },
  { key: "ruin_threshold", label: "Ruin Threshold" },
  { key: "num_trades_forward", label: "Trades Forward" },
];

function SimulationForm({ onResult }: { onResult: (r: MonteCarloResponse) => void }) {
  const [form, setForm] = useState<MonteCarloRequest>({
    trade_pnls: [],
    num_simulations: 1000,
    initial_capital: 1000000,
    ruin_threshold: 0.5,
    num_trades_forward: 500,
  });
  const [pnlInput, setPnlInput] = useState("100,-50,200,-30,150,-80,120,-40");

  const mutation = useMutation({
    mutationFn: (params: MonteCarloRequest) => monteCarloApi.runSimulation(params),
    onSuccess: (data) => onResult(data),
  });

  const handleRun = () => {
    const pnls = pnlInput.split(",").map((s) => parseFloat(s.trim())).filter((n) => !isNaN(n));
    mutation.mutate({ ...form, trade_pnls: pnls });
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Simulation Config</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="space-y-1.5">
          <Label htmlFor="mc-pnls">Trade P&Ls (comma-separated)</Label>
          <textarea
            id="mc-pnls"
            value={pnlInput}
            onChange={(e) => setPnlInput(e.target.value)}
            rows={3}
            className="flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
          />
        </div>
        <div className="grid grid-cols-2 gap-3">
          {CONFIG_FIELDS.map(({ key, label }) => (
            <div key={key} className="space-y-1.5">
              <Label className="text-xs">{label}</Label>
              <Input
                type="number"
                step="any"
                value={form[key] as number}
                onChange={(e) => setForm((prev) => ({ ...prev, [key]: parseFloat(e.target.value) || 0 }))}
              />
            </div>
          ))}
        </div>
        <Button onClick={handleRun} disabled={mutation.isPending}>
          {mutation.isPending && <Loader2 className="mr-2 h-4 w-4 animate-spin" />}
          Run Monte Carlo
        </Button>
      </CardContent>
    </Card>
  );
}

function ResultsPanel({ result }: { result: MonteCarloResponse | null }) {
  if (!result) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12 text-muted-foreground">
          <Dice className="mb-2 h-8 w-8 opacity-40" />
          <span className="text-sm">Run a simulation to see results</span>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Results</CardTitle>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">Probability of Ruin</div>
            <div className={cn("text-lg font-mono tabular-nums", result.probability_of_ruin > 0.3 ? "text-loss" : "text-profit")}>
              {(result.probability_of_ruin * 100).toFixed(1)}%
            </div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">Median Final Capital</div>
            <div className="text-lg font-mono tabular-nums text-primary">{formatINR(result.median_final_capital)}</div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">5th Percentile</div>
            <div className="text-lg font-mono tabular-nums text-loss">{formatINR(result.percentile_5)}</div>
          </div>
          <div className="rounded-lg bg-muted/50 p-3 text-center">
            <div className="text-xs text-muted-foreground">95th Percentile</div>
            <div className="text-lg font-mono tabular-nums text-profit">{formatINR(result.percentile_95)}</div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

export default function MonteCarloPage() {
  const [result, setResult] = useState<MonteCarloResponse | null>(null);
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <Dice className="h-6 w-6" /> Monte Carlo Simulation
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <SimulationForm onResult={setResult} />
        <ResultsPanel result={result} />
      </div>
    </div>
  );
}
