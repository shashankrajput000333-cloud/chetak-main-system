import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Play, Square, FileText } from "lucide-react";
import { toast } from "sonner";
import { simulationApi } from "@/api/endpoints/simulation";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatINR, formatISTDate } from "@/lib/formatters";
import type { PaperSession } from "@/types/simulation";

function StatusBadge({ status }: { status: PaperSession["status"] }) {
  const colors = status === "active"
    ? "bg-[var(--color-profit)]/15 text-[var(--color-profit)] border-[var(--color-profit)]/30"
    : "bg-[var(--color-text-muted)]/15 text-[var(--color-text-muted)] border-[var(--color-text-muted)]/30";
  return <Badge className={`${colors} text-[10px]`}>{status}</Badge>;
}

export function PaperTradingTab() {
  const queryClient = useQueryClient();
  const [strategyType, setStrategyType] = useState("ema_crossover");
  const [symbols, setSymbols] = useState("NSE:RELIANCE");
  const [capital, setCapital] = useState(100000);

  const { data: sessions, isLoading } = useQuery({
    queryKey: ["paper-sessions"],
    queryFn: () => simulationApi.listPaperSessions().then((r) => r.data),
    refetchInterval: 10_000,
  });

  const startMutation = useMutation({
    mutationFn: () =>
      simulationApi.startPaper({
        strategy_type: strategyType,
        symbols: symbols.split(",").map((s) => s.trim()),
        initial_capital: capital,
      }).then((r) => r.data),
    onSuccess: () => {
      toast.success("Paper session started");
      queryClient.invalidateQueries({ queryKey: ["paper-sessions"] });
    },
    onError: (err: Error) => toast.error(`Failed to start: ${err.message}`),
  });

  const stopMutation = useMutation({
    mutationFn: (sessionId: string) => simulationApi.stopPaper(sessionId),
    onSuccess: () => {
      toast.success("Paper session stopped");
      queryClient.invalidateQueries({ queryKey: ["paper-sessions"] });
    },
    onError: (err: Error) => toast.error(`Failed to stop: ${err.message}`),
  });

  return (
    <div className="space-y-4 pt-4">
      {/* Start New Session */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm">Start Paper Session</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-3">
            <div>
              <Label className="text-xs">Strategy</Label>
              <Input value={strategyType} onChange={(e) => setStrategyType(e.target.value)} className="h-8 text-xs" />
            </div>
            <div>
              <Label className="text-xs">Symbols</Label>
              <Input value={symbols} onChange={(e) => setSymbols(e.target.value)} className="h-8 text-xs" placeholder="NSE:RELIANCE,NSE:TCS" />
            </div>
            <div>
              <Label className="text-xs">Initial Capital</Label>
              <Input type="number" value={capital} onChange={(e) => setCapital(Number(e.target.value))} className="h-8 text-xs" />
            </div>
          </div>
          <Button size="sm" className="mt-3" onClick={() => startMutation.mutate()} disabled={startMutation.isPending}>
            <Play size={14} className="mr-1" />
            {startMutation.isPending ? "Starting..." : "Start Session"}
          </Button>
        </CardContent>
      </Card>

      {/* Sessions List */}
      {isLoading && <LoadingSkeleton rows={4} />}

      {!isLoading && (!sessions || sessions.length === 0) && (
        <EmptyState icon={<FileText size={32} />} title="No paper sessions" description="Start a paper trading session to test strategies in real-time" />
      )}

      {sessions && sessions.length > 0 && (
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm">Sessions ({sessions.length})</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-[var(--color-surface-3)]">
                    <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">Strategy</th>
                    <th className="text-left py-2 px-3 text-[var(--color-text-muted)] font-medium">Symbols</th>
                    <th className="text-center py-2 px-3 text-[var(--color-text-muted)] font-medium">Status</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Capital</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Equity</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">P&L</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Trades</th>
                    <th className="text-right py-2 px-3 text-[var(--color-text-muted)] font-medium">Started</th>
                    <th className="text-center py-2 px-3 text-[var(--color-text-muted)] font-medium">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {sessions.map((s) => (
                    <tr key={s.session_id} className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)]">
                      <td className="py-2 px-3 text-[var(--color-text-primary)] font-mono">{s.strategy_type}</td>
                      <td className="py-2 px-3 text-[var(--color-text-secondary)]">{s.symbols.join(", ")}</td>
                      <td className="py-2 px-3 text-center"><StatusBadge status={s.status} /></td>
                      <td className="py-2 px-3 text-right font-mono text-[var(--color-text-secondary)]">{formatINR(s.initial_capital)}</td>
                      <td className="py-2 px-3 text-right font-mono text-[var(--color-text-primary)]">{formatINR(s.current_equity)}</td>
                      <td className="py-2 px-3 text-right font-mono" style={{ color: s.pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatINR(s.pnl)}</td>
                      <td className="py-2 px-3 text-right font-mono text-[var(--color-text-secondary)]">{s.trade_count}</td>
                      <td className="py-2 px-3 text-right text-[var(--color-text-secondary)]">{formatISTDate(s.started_at)}</td>
                      <td className="py-2 px-3 text-center">
                        {s.status === "active" && (
                          <Button variant="destructive" size="sm" className="h-6 text-[10px]" onClick={() => stopMutation.mutate(s.session_id)} disabled={stopMutation.isPending}>
                            <Square size={10} className="mr-1" /> Stop
                          </Button>
                        )}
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
