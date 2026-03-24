import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Play, PieChart, Plus, Trash2 } from "lucide-react";
import { toast } from "sonner";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { simulationApi } from "@/api/endpoints/simulation";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatINR, formatPercent } from "@/lib/formatters";
import type { PortfolioBacktestRequest } from "@/types/simulation";

interface StrategyRow {
  strategy_type: string;
  symbols: string[];
}

export function PortfolioTab() {
  const [rows, setRows] = useState<StrategyRow[]>([
    { strategy_type: "ema_crossover", symbols: ["NSE:RELIANCE"] },
    { strategy_type: "rsi_mean_reversion", symbols: ["NSE:TCS"] },
  ]);
  const [startDate, setStartDate] = useState("2026-01-01");
  const [endDate, setEndDate] = useState("2026-03-01");
  const [capital, setCapital] = useState(200000);

  const mutation = useMutation({
    mutationFn: (data: PortfolioBacktestRequest) => simulationApi.runPortfolio(data).then((r) => r.data),
    onError: (err: Error) => toast.error(`Portfolio backtest failed: ${err.message}`),
  });

  const result = mutation.data;

  const addRow = () => setRows([...rows, { strategy_type: "", symbols: [] }]);
  const removeRow = (idx: number) => setRows(rows.filter((_, i) => i !== idx));
  const updateRow = (idx: number, field: keyof StrategyRow, value: string) => {
    const updated = [...rows];
    if (field === "symbols") {
      updated[idx] = { ...updated[idx], symbols: value.split(",").map((s) => s.trim()) };
    } else {
      updated[idx] = { ...updated[idx], [field]: value };
    }
    setRows(updated);
  };

  const handleRun = () => {
    const strategies = rows.filter((r) => r.strategy_type).map((r) => ({
      strategy_type: r.strategy_type,
      symbols: r.symbols,
    }));
    if (strategies.length < 2) {
      toast.error("Add at least 2 strategies for portfolio backtest");
      return;
    }
    mutation.mutate({ strategies, start_date: startDate, end_date: endDate, initial_capital: capital });
  };

  return (
    <div className="space-y-4 pt-4">
      {/* Form */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm">Portfolio Backtest</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-2">
            {rows.map((row, i) => (
              <div key={i} className="flex gap-2 items-end">
                <div className="flex-1">
                  <Label className="text-xs">Strategy {i + 1}</Label>
                  <Input value={row.strategy_type} onChange={(e) => updateRow(i, "strategy_type", e.target.value)} className="h-8 text-xs" />
                </div>
                <div className="flex-1">
                  <Label className="text-xs">Symbols</Label>
                  <Input value={row.symbols.join(",")} onChange={(e) => updateRow(i, "symbols", e.target.value)} className="h-8 text-xs" placeholder="NSE:RELIANCE" />
                </div>
                <Button variant="ghost" size="sm" className="h-8" onClick={() => removeRow(i)} disabled={rows.length <= 2}>
                  <Trash2 size={14} />
                </Button>
              </div>
            ))}
          </div>
          <Button variant="outline" size="sm" className="mt-2" onClick={addRow}>
            <Plus size={14} className="mr-1" /> Add Strategy
          </Button>

          <div className="grid grid-cols-3 gap-3 mt-3">
            <div>
              <Label className="text-xs">Start Date</Label>
              <Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="h-8 text-xs" />
            </div>
            <div>
              <Label className="text-xs">End Date</Label>
              <Input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="h-8 text-xs" />
            </div>
            <div>
              <Label className="text-xs">Total Capital</Label>
              <Input type="number" value={capital} onChange={(e) => setCapital(Number(e.target.value))} className="h-8 text-xs" />
            </div>
          </div>

          <Button size="sm" className="mt-3" onClick={handleRun} disabled={mutation.isPending}>
            <Play size={14} className="mr-1" />
            {mutation.isPending ? "Running..." : "Run Portfolio Backtest"}
          </Button>
        </CardContent>
      </Card>

      {/* Results */}
      {!result && !mutation.isPending && (
        <EmptyState icon={<PieChart size={32} />} title="No portfolio results" description="Add strategies and run a portfolio backtest" />
      )}

      {result && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <Card>
              <CardContent className="py-3 px-4">
                <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wide">Return</p>
                <p className="text-lg font-semibold font-mono" style={{ color: result.total_return_pct >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatPercent(result.total_return_pct)}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-3 px-4">
                <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wide">Sharpe</p>
                <p className="text-lg font-semibold font-mono">{result.sharpe_ratio.toFixed(2)}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-3 px-4">
                <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wide">Max DD</p>
                <p className="text-lg font-semibold font-mono" style={{ color: "var(--color-loss)" }}>{formatPercent(result.max_drawdown_pct)}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-3 px-4">
                <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wide">Final Equity</p>
                <p className="text-lg font-semibold font-mono">{formatINR(result.final_equity)}</p>
              </CardContent>
            </Card>
          </div>

          {result.equity_curve.length > 0 && (
            <Card>
              <CardHeader className="py-3"><CardTitle className="text-sm">Combined Equity Curve</CardTitle></CardHeader>
              <CardContent>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={result.equity_curve} margin={{ top: 5, right: 5, bottom: 5, left: 5 }}>
                      <XAxis dataKey="timestamp" tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} axisLine={false} tickLine={false} />
                      <YAxis tickFormatter={(v) => formatINR(v)} tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} axisLine={false} tickLine={false} width={60} />
                      <Tooltip contentStyle={{ background: "var(--color-surface-2)", border: "1px solid var(--color-border)", borderRadius: "6px", fontSize: 12 }} formatter={(value: number) => [formatINR(value), "Equity"]} />
                      <Area type="monotone" dataKey="equity" stroke="var(--color-primary)" strokeWidth={2} fill="var(--color-primary)" fillOpacity={0.1} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
