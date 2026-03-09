import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Search, ScanLine } from "lucide-react";
import { toast } from "sonner";
import { simulationApi } from "@/api/endpoints/simulation";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/feedback/empty-state";
import type { ScannerRequest } from "@/types/simulation";

function SignalBadge({ signal }: { signal: string }) {
  const lower = signal.toLowerCase();
  const color = lower.includes("buy") || lower.includes("bullish")
    ? "bg-[var(--color-profit)]/15 text-[var(--color-profit)] border-[var(--color-profit)]/30"
    : lower.includes("sell") || lower.includes("bearish")
      ? "bg-[var(--color-loss)]/15 text-[var(--color-loss)] border-[var(--color-loss)]/30"
      : "bg-[var(--color-primary)]/15 text-[var(--color-primary)] border-[var(--color-primary)]/30";
  return <Badge className={`${color} text-[10px]`}>{signal}</Badge>;
}

export function ScannerTab() {
  const [form, setForm] = useState<ScannerRequest>({
    scan_type: "momentum",
    universe: ["NSE:RELIANCE", "NSE:TCS", "NSE:INFY", "NSE:HDFCBANK", "NSE:ICICIBANK"],
  });

  const mutation = useMutation({
    mutationFn: (data: ScannerRequest) => simulationApi.runScanner(data).then((r) => r.data),
    onError: (err: Error) => toast.error(`Scanner failed: ${err.message}`),
  });

  const results = mutation.data;
  const sorted = results ? [...results].sort((a, b) => b.score - a.score) : [];

  return (
    <div className="space-y-4 pt-4">
      {/* Form */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm">Scanner Parameters</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <Label className="text-xs">Scan Type</Label>
              <Input value={form.scan_type} onChange={(e) => setForm({ ...form, scan_type: e.target.value })} className="h-8 text-xs" placeholder="momentum, mean_reversion, breakout" />
            </div>
            <div className="md:col-span-2">
              <Label className="text-xs">Symbols (comma-separated)</Label>
              <Input
                value={(form.universe ?? []).join(", ")}
                onChange={(e) => setForm({ ...form, universe: e.target.value.split(",").map((s) => s.trim()).filter(Boolean) })}
                className="h-8 text-xs"
                placeholder="NSE:RELIANCE, NSE:TCS, NSE:INFY"
              />
            </div>
          </div>
          <Button size="sm" className="mt-3" onClick={() => mutation.mutate(form)} disabled={mutation.isPending}>
            <Search size={14} className="mr-1" />
            {mutation.isPending ? "Scanning..." : "Run Scanner"}
          </Button>
        </CardContent>
      </Card>

      {/* Results */}
      {!results && !mutation.isPending && (
        <EmptyState icon={<ScanLine size={32} />} title="No scan results" description="Configure a scan type and symbol universe, then run" />
      )}

      {sorted.length > 0 && (
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm">Matches ({sorted.length})</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[var(--color-surface-3)]">
                    <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">Rank</th>
                    <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">Symbol</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Score</th>
                    <th className="text-center py-2 px-3 text-[var(--color-text-muted)] font-medium">Signal</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Metrics</th>
                  </tr>
                </thead>
                <tbody>
                  {sorted.map((r, i) => (
                    <tr key={r.symbol} className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)]">
                      <td className="py-2 px-3 text-[var(--color-text-muted)] font-mono">{i + 1}</td>
                      <td className="py-2 px-3 text-[var(--color-text-primary)] font-mono">{r.symbol}</td>
                      <td className="py-2 px-3 text-right font-mono">
                        <span style={{ color: r.score >= 0.7 ? "var(--color-profit)" : r.score >= 0.4 ? "var(--color-warn)" : "var(--color-text-secondary)" }}>
                          {r.score.toFixed(2)}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-center"><SignalBadge signal={r.signal} /></td>
                      <td className="py-2 px-3 text-right text-[var(--color-text-secondary)]">
                        {Object.entries(r.metrics).map(([k, v]) => `${k}: ${typeof v === "number" ? v.toFixed(2) : v}`).join(" | ")}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
