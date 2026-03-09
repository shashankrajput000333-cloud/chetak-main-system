import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { BarChart, Bar, AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from "recharts";
import { FileText, Download } from "lucide-react";
import { toast } from "sonner";
import { reportsApi } from "@/api/endpoints/reports";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatINR } from "@/lib/formatters";

export default function ReportsPage() {
  const [exportStart, setExportStart] = useState("");
  const [exportEnd, setExportEnd] = useState("");

  const { data: pnl, isLoading: pnlLoading } = useQuery({
    queryKey: ["reports-pnl"],
    queryFn: () => reportsApi.getPnL().then((r) => r.data),
  });

  const { data: tax } = useQuery({
    queryKey: ["reports-tax"],
    queryFn: () => reportsApi.getTaxSummary().then((r) => r.data),
  });

  const { data: margin } = useQuery({
    queryKey: ["reports-margin"],
    queryFn: () => reportsApi.getMarginHistory().then((r) => r.data),
  });

  async function handleExport() {
    try {
      const response = await reportsApi.exportTrades({
        start_date: exportStart || undefined,
        end_date: exportEnd || undefined,
      });
      const url = window.URL.createObjectURL(new Blob([response.data]));
      const a = document.createElement("a");
      a.href = url;
      a.download = "trades-export.csv";
      a.click();
      window.URL.revokeObjectURL(url);
      toast.success("Trade report exported");
    } catch {
      toast.error("Export failed");
    }
  }

  if (pnlLoading) return <LoadingSkeleton rows={8} />;

  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <FileText size={20} className="text-[var(--color-primary)]" />
          <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">Reports</h1>
        </div>
        <div className="flex items-center gap-2">
          <Input type="date" value={exportStart} onChange={(e) => setExportStart(e.target.value)} className="h-8 text-xs w-32" />
          <Input type="date" value={exportEnd} onChange={(e) => setExportEnd(e.target.value)} className="h-8 text-xs w-32" />
          <Button size="sm" onClick={handleExport}><Download size={14} /> Export</Button>
        </div>
      </div>

      {/* PnL Summary */}
      {pnl && (
        <div className="space-y-3">
          <div className="grid grid-cols-3 gap-3">
            <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-xs text-[var(--color-text-muted)] mb-1">Total PnL</p><p className="text-lg font-semibold" style={{ color: pnl.total_pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatINR(pnl.total_pnl)}</p></CardContent></Card>
            <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-xs text-[var(--color-text-muted)] mb-1">Net PnL</p><p className="text-lg font-semibold" style={{ color: pnl.net_pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatINR(pnl.net_pnl)}</p></CardContent></Card>
            <Card className="bg-[var(--color-surface-2)]"><CardContent className="pt-4 pb-4"><p className="text-xs text-[var(--color-text-muted)] mb-1">Total Fees</p><p className="text-lg font-semibold text-[var(--color-loss)]">{formatINR(pnl.total_fees)}</p></CardContent></Card>
          </div>
          {pnl.entries.length > 0 && (
            <Card className="bg-[var(--color-surface-1)]">
              <CardHeader><CardTitle className="text-sm">PnL by Symbol</CardTitle></CardHeader>
              <CardContent>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={pnl.entries}>
                      <XAxis dataKey="symbol" tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} axisLine={false} tickLine={false} />
                      <YAxis tickFormatter={(v: number) => formatINR(v)} tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} axisLine={false} tickLine={false} width={60} />
                      <Tooltip contentStyle={{ background: "var(--color-surface-2)", border: "1px solid var(--color-border)", borderRadius: "6px", fontSize: 12 }} formatter={(v: number) => [formatINR(v), "PnL"]} />
                      <Bar dataKey="realized_pnl" fill="var(--color-primary)" radius={[3, 3, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {/* Tax Summary */}
      {tax && (
        <Card className="bg-[var(--color-surface-1)]">
          <CardHeader><CardTitle className="text-sm">Tax Summary - {tax.financial_year}</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Short-Term Gain</p><p className="text-sm font-mono text-[var(--color-profit)]">{formatINR(tax.short_term_gain)}</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Long-Term Gain</p><p className="text-sm font-mono text-[var(--color-profit)]">{formatINR(tax.long_term_gain)}</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Estimated Tax</p><p className="text-sm font-mono text-[var(--color-text-primary)]">{formatINR(tax.estimated_tax)}</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">STT Paid</p><p className="text-sm font-mono text-[var(--color-text-primary)]">{formatINR(tax.stt_paid)}</p></div>
            </div>
            {tax.categories.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead><tr className="border-b border-[var(--color-surface-3)]">
                    <th className="text-left py-2 px-3 font-medium text-[var(--color-text-muted)]">Category</th>
                    <th className="text-right py-2 px-3 font-medium text-[var(--color-text-muted)]">Gain</th>
                    <th className="text-right py-2 px-3 font-medium text-[var(--color-text-muted)]">Tax</th>
                    <th className="text-right py-2 px-3 font-medium text-[var(--color-text-muted)]">Turnover</th>
                  </tr></thead>
                  <tbody>{tax.categories.map((c) => (
                    <tr key={c.category} className="border-b border-[var(--color-surface-2)]">
                      <td className="py-1.5 px-3 text-[var(--color-text-primary)]">{c.category}</td>
                      <td className="py-1.5 px-3 text-right font-mono" style={{ color: c.gain >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatINR(c.gain)}</td>
                      <td className="py-1.5 px-3 text-right font-mono text-[var(--color-text-secondary)]">{formatINR(c.tax)}</td>
                      <td className="py-1.5 px-3 text-right font-mono text-[var(--color-text-secondary)]">{formatINR(c.turnover)}</td>
                    </tr>
                  ))}</tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Margin Utilization */}
      {margin && margin.snapshots.length > 0 && (
        <Card className="bg-[var(--color-surface-1)]">
          <CardHeader><CardTitle className="text-sm">Margin Utilization</CardTitle></CardHeader>
          <CardContent>
            <div className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={margin.snapshots}>
                  <XAxis dataKey="timestamp" tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} axisLine={false} tickLine={false} />
                  <YAxis tickFormatter={(v: number) => `${v}%`} tick={{ fontSize: 10, fill: "var(--color-text-muted)" }} axisLine={false} tickLine={false} width={40} />
                  <Tooltip contentStyle={{ background: "var(--color-surface-2)", border: "1px solid var(--color-border)", borderRadius: "6px", fontSize: 12 }} formatter={(v: number) => [`${v.toFixed(1)}%`, "Utilization"]} />
                  <Area type="monotone" dataKey="utilization_pct" stroke="var(--color-primary)" fill="var(--color-primary)" fillOpacity={0.15} />
                </AreaChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      )}

      {!pnl && !tax && !margin && (
        <EmptyState icon={<FileText size={32} />} title="No report data" description="Reports will be available once trading activity begins." />
      )}
    </div>
  );
}
