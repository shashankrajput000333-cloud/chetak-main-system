import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Play, Brain } from "lucide-react";
import { toast } from "sonner";
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { simulationApi } from "@/api/endpoints/simulation";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatINR, formatPercent } from "@/lib/formatters";
import type { BacktestRequest } from "@/types/simulation";

function KPICard({ label, value, color }: { label: string; value: string; color?: string }) {
  return (
    <Card>
      <CardContent className="py-3 px-4">
        <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wide">{label}</p>
        <p className="text-lg font-semibold font-mono" style={{ color }}>{value}</p>
      </CardContent>
    </Card>
  );
}

export function MLBacktestTab() {
  const [form, setForm] = useState<BacktestRequest>({
    strategy_type: "ml_signal",
    symbols: ["NSE:RELIANCE"],
    start_date: "2026-01-01",
    end_date: "2026-03-01",
    initial_capital: 100000,
  });

  const mutation = useMutation({
    mutationFn: (data: BacktestRequest) => simulationApi.runML(data).then((r) => r.data),
    onError: (err: Error) => toast.error(`ML backtest failed: ${err.message}`),
  });

  const result = mutation.data;

  return (
    <div className="space-y-4 pt-4">
      {/* Form */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm flex items-center gap-1.5">
            <Brain size={14} className="text-[var(--color-primary)]" />
            ML-Enhanced Backtest
          </CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <div>
              <Label className="text-xs">Strategy</Label>
              <Input value={form.strategy_type} onChange={(e) => setForm({ ...form, strategy_type: e.target.value })} className="h-8 text-xs" />
            </div>
            <div>
              <Label className="text-xs">Symbols</Label>
              <Input value={form.symbols.join(",")} onChange={(e) => setForm({ ...form, symbols: e.target.value.split(",").map((s) => s.trim()) })} className="h-8 text-xs" placeholder="NSE:RELIANCE,NSE:TCS" />
            </div>
            <div>
              <Label className="text-xs">Start Date</Label>
              <Input type="date" value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} className="h-8 text-xs" />
            </div>
            <div>
              <Label className="text-xs">End Date</Label>
              <Input type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} className="h-8 text-xs" />
            </div>
            <div>
              <Label className="text-xs">Capital</Label>
              <Input type="number" value={form.initial_capital} onChange={(e) => setForm({ ...form, initial_capital: Number(e.target.value) })} className="h-8 text-xs" />
            </div>
          </div>
          <Button size="sm" className="mt-3" onClick={() => mutation.mutate(form)} disabled={mutation.isPending}>
            <Play size={14} className="mr-1" />
            {mutation.isPending ? "Running ML..." : "Run ML Backtest"}
          </Button>
        </CardContent>
      </Card>

      {/* Empty state */}
      {!result && !mutation.isPending && (
        <EmptyState icon={<Brain size={32} />} title="No ML backtest results" description="Run a backtest with ML-enhanced signal filtering and position sizing" />
      )}

      {result && (
        <>
          {/* KPIs */}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            <KPICard label="Total Return" value={formatPercent(result.total_return_pct)} color={result.total_return_pct >= 0 ? "var(--color-profit)" : "var(--color-loss)"} />
            <KPICard label="Sharpe Ratio" value={result.sharpe_ratio.toFixed(2)} color={result.sharpe_ratio >= 1 ? "var(--color-profit)" : "var(--color-loss)"} />
            <KPICard label="Max Drawdown" value={formatPercent(result.max_drawdown_pct)} color="var(--color-loss)" />
            <KPICard label="Win Rate" value={formatPercent(result.win_rate * 100)} />
            <KPICard label="Profit Factor" value={result.profit_factor.toFixed(2)} color={result.profit_factor >= 1.5 ? "var(--color-profit)" : "var(--color-loss)"} />
          </div>

          {/* Equity Curve */}
          {result.equity_curve.length > 0 && (
            <Card>
              <CardHeader className="py-3"><CardTitle className="text-sm">ML Equity Curve</CardTitle></CardHeader>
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

          {/* Trades Table */}
          {result.trades.length > 0 && (
            <Card>
              <CardHeader className="py-3"><CardTitle className="text-sm">ML Trades ({result.trades.length})</CardTitle></CardHeader>
              <CardContent>
                <div className="overflow-x-auto max-h-64">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-[var(--color-surface-3)]">
                        <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">Symbol</th>
                        <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">Side</th>
                        <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Entry</th>
                        <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Exit</th>
                        <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Qty</th>
                        <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Return</th>
                        <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">P&L</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.trades.map((t, i) => (
                        <tr key={i} className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)]">
                          <td className="py-2 px-3 text-[var(--color-text-primary)] font-mono">{t.symbol}</td>
                          <td className="py-2 px-3"><Badge className={t.side === "BUY" ? "bg-[var(--color-profit)]/15 text-[var(--color-profit)]" : "bg-[var(--color-loss)]/15 text-[var(--color-loss)]"}>{t.side}</Badge></td>
                          <td className="py-2 px-3 text-right font-mono text-[var(--color-text-secondary)]">{formatINR(t.entry_price)}</td>
                          <td className="py-2 px-3 text-right font-mono text-[var(--color-text-secondary)]">{formatINR(t.exit_price)}</td>
                          <td className="py-2 px-3 text-right font-mono text-[var(--color-text-secondary)]">{t.quantity}</td>
                          <td className="py-2 px-3 text-right font-mono" style={{ color: t.return_pct >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatPercent(t.return_pct)}</td>
                          <td className="py-2 px-3 text-right font-mono" style={{ color: t.pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatINR(t.pnl)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
