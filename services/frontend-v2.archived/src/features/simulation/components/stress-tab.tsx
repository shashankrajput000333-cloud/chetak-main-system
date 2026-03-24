import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Play, ShieldAlert } from "lucide-react";
import { toast } from "sonner";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from "recharts";
import { simulationApi } from "@/api/endpoints/simulation";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatINR, formatPercent } from "@/lib/formatters";
import type { StressTestRequest } from "@/types/simulation";

const SCENARIOS = [
  { id: "market_crash", label: "Market Crash (-20%)" },
  { id: "flash_crash", label: "Flash Crash (-10% intraday)" },
  { id: "high_volatility", label: "High Volatility (3x)" },
  { id: "low_liquidity", label: "Low Liquidity" },
  { id: "gap_down", label: "Gap Down (-5%)" },
  { id: "rate_hike", label: "Rate Hike Shock" },
] as const;

export function StressTab() {
  const [symbols, setSymbols] = useState("NSE:RELIANCE,NSE:TCS");
  const [selected, setSelected] = useState<Set<string>>(new Set(["market_crash", "flash_crash", "high_volatility"]));

  const mutation = useMutation({
    mutationFn: (data: StressTestRequest) => simulationApi.runStress(data).then((r) => r.data),
    onError: (err: Error) => toast.error(`Stress test failed: ${err.message}`),
  });

  const result = mutation.data;

  const toggle = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  };

  const handleRun = () => {
    if (selected.size === 0) {
      toast.error("Select at least one scenario");
      return;
    }
    mutation.mutate({
      symbols: symbols.split(",").map((s) => s.trim()),
      scenarios: Array.from(selected),
    });
  };

  const chartData = result?.scenarios.map((s) => ({
    name: s.name,
    impact: s.portfolio_impact_pct,
  })) ?? [];

  return (
    <div className="space-y-4 pt-4">
      {/* Form */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm">Stress Test Parameters</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="mb-3">
            <Label className="text-xs">Symbols</Label>
            <Input value={symbols} onChange={(e) => setSymbols(e.target.value)} className="h-8 text-xs" placeholder="NSE:RELIANCE,NSE:TCS" />
          </div>

          <Label className="text-xs">Scenarios</Label>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-2 mt-1">
            {SCENARIOS.map((s) => (
              <button
                key={s.id}
                onClick={() => toggle(s.id)}
                className={`text-xs py-1.5 px-3 rounded border transition-colors ${
                  selected.has(s.id)
                    ? "bg-[var(--color-primary)]/15 border-[var(--color-primary)] text-[var(--color-primary)]"
                    : "bg-[var(--color-surface-1)] border-[var(--color-border)] text-[var(--color-text-secondary)]"
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>

          <Button size="sm" className="mt-3" onClick={handleRun} disabled={mutation.isPending}>
            <Play size={14} className="mr-1" />
            {mutation.isPending ? "Running..." : "Run Stress Test"}
          </Button>
        </CardContent>
      </Card>

      {/* Results */}
      {!result && !mutation.isPending && (
        <EmptyState icon={<ShieldAlert size={32} />} title="No stress test results" description="Select scenarios and run a stress test" />
      )}

      {result && (
        <>
          {/* Summary */}
          <div className="grid grid-cols-2 gap-3">
            <Card>
              <CardContent className="py-3 px-4">
                <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wide">Worst Case Loss</p>
                <p className="text-lg font-semibold font-mono" style={{ color: "var(--color-loss)" }}>{formatINR(result.worst_case_loss)}</p>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="py-3 px-4">
                <p className="text-[10px] text-[var(--color-text-muted)] uppercase tracking-wide">Portfolio Value (Worst)</p>
                <p className="text-lg font-semibold font-mono">{formatINR(result.portfolio_value)}</p>
              </CardContent>
            </Card>
          </div>

          {/* Impact Chart */}
          {chartData.length > 0 && (
            <Card>
              <CardHeader className="py-3"><CardTitle className="text-sm">Scenario Impact</CardTitle></CardHeader>
              <CardContent>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData} layout="vertical" margin={{ top: 5, right: 20, bottom: 5, left: 100 }}>
                      <XAxis type="number" tickFormatter={(v) => `${v.toFixed(1)}%`} tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} />
                      <YAxis type="category" dataKey="name" tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} width={90} />
                      <Tooltip contentStyle={{ background: "var(--color-surface-2)", border: "1px solid var(--color-border)", borderRadius: "6px", fontSize: 12 }} formatter={(value: number) => [formatPercent(value), "Impact"]} />
                      <Bar dataKey="impact" radius={[0, 4, 4, 0]}>
                        {chartData.map((entry, idx) => (
                          <Cell key={idx} fill={entry.impact < 0 ? "var(--color-loss)" : "var(--color-profit)"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Scenarios Table */}
          <Card>
            <CardHeader className="py-3"><CardTitle className="text-sm">Detailed Results</CardTitle></CardHeader>
            <CardContent>
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[var(--color-surface-3)]">
                    <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">Scenario</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Impact</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Portfolio Value</th>
                    <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">Description</th>
                  </tr>
                </thead>
                <tbody>
                  {result.scenarios.map((s) => (
                    <tr key={s.name} className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)]">
                      <td className="py-2 px-3 text-[var(--color-text-primary)] font-medium">{s.name}</td>
                      <td className="py-2 px-3 text-right font-mono" style={{ color: s.portfolio_impact_pct < 0 ? "var(--color-loss)" : "var(--color-profit)" }}>{formatPercent(s.portfolio_impact_pct)}</td>
                      <td className="py-2 px-3 text-right font-mono text-[var(--color-text-secondary)]">{formatINR(s.portfolio_value)}</td>
                      <td className="py-2 px-3 text-[var(--color-text-secondary)]">{s.description}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
