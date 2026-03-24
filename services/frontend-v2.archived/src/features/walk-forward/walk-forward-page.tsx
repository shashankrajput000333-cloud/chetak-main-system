import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { GitBranch, Play, AlertTriangle } from "lucide-react";
import { toast } from "sonner";
import { walkForwardApi } from "@/api/endpoints/walk-forward";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatPercent } from "@/lib/formatters";
import type { WalkForwardRequest, WalkForwardResult, WalkForwardFold } from "@/types/walk-forward";

function FoldRow({ fold, index }: { fold: WalkForwardFold; index: number }) {
  const sharpeColor = fold.out_sample_sharpe >= 1.5 ? "var(--color-profit)" : fold.out_sample_sharpe >= 0.5 ? "var(--color-warn)" : "var(--color-loss)";
  return (
    <tr className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)]">
      <td className="py-2 px-3 text-center text-xs font-mono">{index + 1}</td>
      <td className="py-2 px-3 text-xs">{fold.in_sample_start} - {fold.in_sample_end}</td>
      <td className="py-2 px-3 text-xs">{fold.out_sample_start} - {fold.out_sample_end}</td>
      <td className="py-2 px-3 text-right text-xs font-mono" style={{ color: sharpeColor }}>{fold.out_sample_sharpe.toFixed(2)}</td>
      <td className="py-2 px-3 text-right text-xs font-mono" style={{ color: fold.return_pct >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatPercent(fold.return_pct * 100)}</td>
      <td className="py-2 px-3 text-right text-xs font-mono">{fold.total_trades}</td>
    </tr>
  );
}

export default function WalkForwardPage() {
  const [strategyType, setStrategyType] = useState("");
  const [symbols, setSymbols] = useState("");
  const [numFolds, setNumFolds] = useState("5");
  const [inSamplePct, setInSamplePct] = useState("0.7");
  const [startDate, setStartDate] = useState("");
  const [endDate, setEndDate] = useState("");

  const mutation = useMutation({
    mutationFn: async (data: WalkForwardRequest): Promise<WalkForwardResult> => {
      const runRes = await walkForwardApi.run(data);
      const uid = runRes.data.result_uid;
      const resultRes = await walkForwardApi.getResult(uid);
      return resultRes.data;
    },
    onError: () => { toast.error("Walk-forward analysis failed"); },
  });

  const result = mutation.data;

  function handleRun() {
    if (!strategyType.trim()) { toast.error("Enter a strategy type"); return; }
    if (!startDate || !endDate) { toast.error("Select start and end dates"); return; }
    const symbolList = symbols.split(",").map((s) => s.trim()).filter(Boolean);
    if (symbolList.length === 0) { toast.error("Enter at least one symbol"); return; }
    mutation.mutate({
      strategy_type: strategyType, symbols: symbolList,
      num_folds: Number(numFolds) || 5,
      in_sample_pct: Number(inSamplePct) || 0.7,
      start_date: startDate, end_date: endDate,
    });
  }

  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center gap-2">
        <GitBranch size={20} className="text-[var(--color-primary)]" />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">Walk-Forward Analysis</h1>
      </div>

      <Card className="bg-[var(--color-surface-1)]">
        <CardHeader><CardTitle className="text-sm">Parameters</CardTitle></CardHeader>
        <CardContent className="space-y-4">
          <div className="grid grid-cols-2 lg:grid-cols-3 gap-3">
            <div className="space-y-1.5"><Label className="text-xs">Strategy Type</Label><Input value={strategyType} onChange={(e) => setStrategyType(e.target.value)} placeholder="ema_crossover" className="h-8 text-sm" /></div>
            <div className="space-y-1.5"><Label className="text-xs">Symbols</Label><Input value={symbols} onChange={(e) => setSymbols(e.target.value)} placeholder="NSE:RELIANCE, NSE:TCS" className="h-8 text-sm" /></div>
            <div className="space-y-1.5"><Label className="text-xs">Folds</Label><Input type="number" value={numFolds} onChange={(e) => setNumFolds(e.target.value)} min={2} max={20} className="h-8 text-sm" /></div>
            <div className="space-y-1.5"><Label className="text-xs">In-Sample %</Label><Input type="number" value={inSamplePct} onChange={(e) => setInSamplePct(e.target.value)} min={0.5} max={0.9} step={0.05} className="h-8 text-sm" /></div>
            <div className="space-y-1.5"><Label className="text-xs">Start</Label><Input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="h-8 text-sm" /></div>
            <div className="space-y-1.5"><Label className="text-xs">End</Label><Input type="date" value={endDate} onChange={(e) => setEndDate(e.target.value)} className="h-8 text-sm" /></div>
          </div>
          <Button onClick={handleRun} disabled={mutation.isPending}><Play size={16} />{mutation.isPending ? "Analyzing..." : "Run Walk-Forward"}</Button>
        </CardContent>
      </Card>

      {mutation.isError && (
        <Card className="border-[var(--color-loss)]"><CardContent className="pt-4 pb-4"><div className="flex items-center gap-2 text-[var(--color-loss)]"><AlertTriangle size={16} /><span className="text-sm">Analysis failed.</span></div></CardContent></Card>
      )}

      {result ? (
        <div className="space-y-4">
          <Card className="bg-[var(--color-surface-1)]">
            <CardHeader><CardTitle className="text-sm">Fold Details</CardTitle></CardHeader>
            <CardContent>
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead><tr className="border-b border-[var(--color-surface-3)]">
                    <th className="text-center py-2 px-3 font-medium">Fold</th>
                    <th className="text-left py-2 px-3 font-medium">Train</th>
                    <th className="text-left py-2 px-3 font-medium">Test</th>
                    <th className="text-right py-2 px-3 font-medium">Sharpe</th>
                    <th className="text-right py-2 px-3 font-medium">Return</th>
                    <th className="text-right py-2 px-3 font-medium">Trades</th>
                  </tr></thead>
                  <tbody>{result.folds.map((fold, i) => (<FoldRow key={i} fold={fold} index={i} />))}</tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : !mutation.isPending && !mutation.isError && (
        <EmptyState icon={<GitBranch size={32} />} title="No analysis results" description="Run walk-forward analysis to evaluate strategy robustness." />
      )}
    </div>
  );
}
