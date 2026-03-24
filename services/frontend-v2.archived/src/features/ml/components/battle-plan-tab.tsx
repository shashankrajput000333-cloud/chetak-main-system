import { useQuery } from "@tanstack/react-query";
import { Swords, BookOpen, GraduationCap } from "lucide-react";
import { mlApi } from "@/api/endpoints/ml";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatPercent, formatINR } from "@/lib/formatters";

export function BattlePlanTab() {
  const { data: plan, isLoading: planLoading } = useQuery({
    queryKey: ["ml-battle-plan"],
    queryFn: () => mlApi.getBattlePlan().then((r) => r.data),
    refetchInterval: 30_000,
  });

  const { data: reportCard, isLoading: reportLoading } = useQuery({
    queryKey: ["ml-report-card"],
    queryFn: () => mlApi.getReportCard().then((r) => r.data),
    refetchInterval: 30_000,
  });

  const { data: learningLog } = useQuery({
    queryKey: ["ml-learning-log"],
    queryFn: () => mlApi.getLearningLog().then((r) => r.data),
    refetchInterval: 30_000,
  });

  if (planLoading || reportLoading) return <LoadingSkeleton rows={6} />;

  return (
    <div className="space-y-4 pt-4">
      {plan ? (
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center justify-between">
              <span className="flex items-center gap-2">
                <Swords size={16} className="text-[var(--color-primary)]" />
                Battle Plan
              </span>
              <div className="flex items-center gap-2">
                <Badge variant="outline">{plan.regime}</Badge>
                {plan.meta_labeler_active && <Badge className="bg-[var(--color-profit)]/15 text-[var(--color-profit)]">Meta-Labeler ON</Badge>}
              </div>
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-3 gap-3">
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Sizer</p><p className="text-sm font-mono text-[var(--color-text-primary)]">{plan.position_sizer}</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Risk Budget</p><p className="text-sm font-mono text-[var(--color-text-primary)]">{formatINR(plan.risk_budget)}</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Strategies</p><p className="text-sm font-mono text-[var(--color-text-primary)]">{plan.allocations.length}</p></div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead><tr className="border-b border-[var(--color-surface-3)]">
                  <th className="text-left py-2 px-3 font-medium text-[var(--color-text-muted)]">Strategy</th>
                  <th className="text-right py-2 px-3 font-medium text-[var(--color-text-muted)]">Weight</th>
                  <th className="text-left py-2 px-3 font-medium text-[var(--color-text-muted)]">Reason</th>
                </tr></thead>
                <tbody>
                  {plan.allocations.map((al) => (
                    <tr key={al.strategy_id} className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)]">
                      <td className="py-2 px-3 font-mono text-[var(--color-text-primary)]">{al.strategy_id}</td>
                      <td className="py-2 px-3 text-right font-mono" style={{ color: al.weight > 0.15 ? "var(--color-profit)" : "var(--color-text-secondary)" }}>{formatPercent(al.weight * 100)}</td>
                      <td className="py-2 px-3 text-[var(--color-text-secondary)]">{al.reason}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      ) : (
        <EmptyState icon={<Swords size={32} />} title="No battle plan" description="The autonomous pipeline has not generated a battle plan yet" />
      )}

      {reportCard && (
        <Card>
          <CardHeader className="py-3"><CardTitle className="text-sm font-medium flex items-center gap-2"><BookOpen size={16} className="text-[var(--color-info)]" />Report Card</CardTitle></CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-2 gap-3">
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Daily PnL</p><p className="text-sm font-mono" style={{ color: reportCard.daily_pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatINR(reportCard.daily_pnl)}</p></div>
              <div className="rounded-md bg-[var(--color-surface-2)] px-3 py-2"><p className="text-[10px] text-[var(--color-text-muted)] uppercase">Weekly PnL</p><p className="text-sm font-mono" style={{ color: reportCard.weekly_pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatINR(reportCard.weekly_pnl)}</p></div>
            </div>
            {reportCard.strategy_performance.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-xs"><thead><tr className="border-b border-[var(--color-surface-3)]">
                  <th className="text-left py-2 px-3 font-medium">Strategy</th>
                  <th className="text-right py-2 px-3 font-medium">PnL</th>
                  <th className="text-right py-2 px-3 font-medium">Trades</th>
                </tr></thead><tbody>
                  {reportCard.strategy_performance.map((sp) => (
                    <tr key={sp.strategy_id} className="border-b border-[var(--color-surface-2)]">
                      <td className="py-1.5 px-3 font-mono text-[var(--color-text-primary)]">{sp.strategy_id}</td>
                      <td className="py-1.5 px-3 text-right font-mono" style={{ color: sp.pnl >= 0 ? "var(--color-profit)" : "var(--color-loss)" }}>{formatINR(sp.pnl)}</td>
                      <td className="py-1.5 px-3 text-right font-mono text-[var(--color-text-secondary)]">{sp.trades}</td>
                    </tr>
                  ))}
                </tbody></table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {learningLog && learningLog.length > 0 && (
        <Card>
          <CardHeader className="py-3"><CardTitle className="text-sm font-medium flex items-center gap-2"><GraduationCap size={16} className="text-[var(--color-warn)]" />Learning Log</CardTitle></CardHeader>
          <CardContent>
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {learningLog.slice(0, 20).map((entry, i) => (
                <div key={i} className="flex items-start gap-3 rounded-md bg-[var(--color-surface-2)] px-3 py-2">
                  <span className="text-[10px] text-[var(--color-text-muted)] font-mono whitespace-nowrap mt-0.5">{entry.date}</span>
                  <div className="text-xs text-[var(--color-text-secondary)]">
                    <span className="font-medium text-[var(--color-text-primary)]">{entry.action}</span>
                    <span className="ml-1.5 font-mono text-[var(--color-primary)]">[{entry.strategy_id}]</span>
                    {entry.details && <span className="ml-1.5">{entry.details}</span>}
                  </div>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
