import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Repeat, Play, Loader2 } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { walkForwardApi } from "@/api/endpoints/walkForward";
import type { WalkForwardRequest, WalkForwardResponse } from "@/api/endpoints/walkForward";

function WalkForwardForm({ onResult }: { onResult: (r: WalkForwardResponse) => void }) {
  const [form, setForm] = useState<WalkForwardRequest>({
    strategy_name: "",
    symbols: ["NIFTY"],
    start_date: "2024-01-01",
    end_date: "2024-12-31",
    param_grid: {},
    n_windows: 5,
    train_pct: 0.7,
    initial_capital: 1000000,
  });
  const mutation = useMutation({
    mutationFn: (params: WalkForwardRequest) => walkForwardApi.runAnalysis(params),
    onSuccess: (data) => onResult(data),
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">Walk-Forward Config</CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-2 gap-3">
          <div className="space-y-1.5">
            <Label htmlFor="wf-strategy">Strategy</Label>
            <Input
              id="wf-strategy"
              value={form.strategy_name}
              onChange={(e) => setForm((prev) => ({ ...prev, strategy_name: e.target.value }))}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="wf-symbols">Symbols (comma)</Label>
            <Input
              id="wf-symbols"
              value={form.symbols.join(",")}
              onChange={(e) => setForm((prev) => ({ ...prev, symbols: e.target.value.split(",").map((s) => s.trim()) }))}
            />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="wf-start">Start Date</Label>
            <Input id="wf-start" type="date" value={form.start_date} onChange={(e) => setForm((prev) => ({ ...prev, start_date: e.target.value }))} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="wf-end">End Date</Label>
            <Input id="wf-end" type="date" value={form.end_date} onChange={(e) => setForm((prev) => ({ ...prev, end_date: e.target.value }))} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="wf-windows">Windows</Label>
            <Input id="wf-windows" type="number" value={form.n_windows} onChange={(e) => setForm((prev) => ({ ...prev, n_windows: parseInt(e.target.value) || 5 }))} />
          </div>
          <div className="space-y-1.5">
            <Label htmlFor="wf-train">Train %</Label>
            <Input id="wf-train" type="number" step="0.05" value={form.train_pct} onChange={(e) => setForm((prev) => ({ ...prev, train_pct: parseFloat(e.target.value) || 0.7 }))} />
          </div>
        </div>
        <Button onClick={() => mutation.mutate(form)} disabled={mutation.isPending}>
          {mutation.isPending ? <Loader2 className="mr-1 h-4 w-4 animate-spin" /> : <Play className="mr-1 h-4 w-4" />}
          Run Analysis
        </Button>
      </CardContent>
    </Card>
  );
}

function ResultsTable({ result }: { result: WalkForwardResponse | null }) {
  if (!result || result.windows.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12 text-muted-foreground">
          <Repeat className="mb-2 h-8 w-8 opacity-40" />
          <span className="text-sm">Run walk-forward analysis to see results</span>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-sm font-medium">
          Window Results <span className="text-muted-foreground">(Aggregated Sharpe: {result.aggregated_sharpe.toFixed(2)})</span>
        </CardTitle>
      </CardHeader>
      <CardContent>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Window</TableHead>
              <TableHead className="text-right">Train Sharpe</TableHead>
              <TableHead className="text-right">Test Sharpe</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {result.windows.map((w) => (
              <TableRow key={w.window_idx}>
                <TableCell className="font-medium">#{w.window_idx + 1}</TableCell>
                <TableCell className="text-right font-mono tabular-nums">{w.train_sharpe.toFixed(2)}</TableCell>
                <TableCell className={cn("text-right font-mono tabular-nums", w.test_sharpe >= 0 ? "text-profit" : "text-loss")}>
                  {w.test_sharpe.toFixed(2)}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}

export default function WalkForwardPage() {
  const [result, setResult] = useState<WalkForwardResponse | null>(null);
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <Repeat className="h-6 w-6" /> Walk-Forward Analysis
      </h1>
      <div className="grid gap-6 lg:grid-cols-2">
        <WalkForwardForm onResult={setResult} />
        <ResultsTable result={result} />
      </div>
    </div>
  );
}
