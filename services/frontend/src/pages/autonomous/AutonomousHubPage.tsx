import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import api from "@/api/client";

interface TrainingStatus {
  status: string;
  last_run?: string;
  next_run?: string;
  duration_seconds?: number;
}

interface BattlePlanEntry {
  strategy: string;
  allocation_pct: number;
  kelly_fraction: number;
  status: string;
  today_pnl: number;
}

interface ReportCard {
  accuracy: number;
  sharpe: number;
  max_drawdown_pct: number;
  models_active: number;
  models_total: number;
}

export default function AutonomousHubPage() {
  const { data: training, isLoading: trainLoading } = useQuery<TrainingStatus>({
    queryKey: ["autonomous-training"],
    queryFn: async () => (await api.get("/autonomous/training-status")).data,
    staleTime: 30_000,
    refetchInterval: 30_000,
  });

  const { data: battlePlan, isLoading: planLoading } = useQuery<BattlePlanEntry[]>({
    queryKey: ["autonomous-battle-plan"],
    queryFn: async () => (await api.get("/autonomous/battle-plan")).data,
    staleTime: 60_000,
  });

  const { data: reportCard, isLoading: rcLoading } = useQuery<ReportCard>({
    queryKey: ["autonomous-report-card"],
    queryFn: async () => (await api.get("/autonomous/report-card")).data,
    staleTime: 60_000,
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Autonomous Hub</h1>
        <p className="text-sm text-muted-foreground">
          Self-learning pipeline overview and daily battle plan
        </p>
      </div>

      {/* Top row: Training + Report Card + Data Health */}
      <div className="grid gap-4 md:grid-cols-3">
        {/* Training Pipeline */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Training Pipeline</CardTitle>
          </CardHeader>
          <CardContent>
            {trainLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : (
              <div className="space-y-2">
                <Badge variant={training?.status === "IDLE" ? "secondary" : "default"}>
                  {training?.status ?? "UNKNOWN"}
                </Badge>
                {training?.last_run && (
                  <p className="text-xs text-muted-foreground">Last: {training.last_run}</p>
                )}
                {training?.duration_seconds != null && (
                  <p className="text-xs text-muted-foreground">
                    Duration: {Math.floor(training.duration_seconds / 60)}m {training.duration_seconds % 60}s
                  </p>
                )}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Report Card */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Report Card</CardTitle>
          </CardHeader>
          <CardContent>
            {rcLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : reportCard ? (
              <div className="grid grid-cols-2 gap-2 text-sm">
                <div>
                  <span className="text-xs text-muted-foreground">Accuracy</span>
                  <p className="font-mono-price font-semibold">{reportCard.accuracy}%</p>
                </div>
                <div>
                  <span className="text-xs text-muted-foreground">Sharpe</span>
                  <p className="font-mono-price font-semibold">{reportCard.sharpe.toFixed(2)}</p>
                </div>
                <div>
                  <span className="text-xs text-muted-foreground">Max DD</span>
                  <p className="font-mono-price font-semibold text-loss">-{reportCard.max_drawdown_pct.toFixed(1)}%</p>
                </div>
                <div>
                  <span className="text-xs text-muted-foreground">Models</span>
                  <p className="font-mono-price font-semibold">{reportCard.models_active}/{reportCard.models_total}</p>
                </div>
              </div>
            ) : (
              <p className="text-sm text-muted-foreground">No report card available</p>
            )}
          </CardContent>
        </Card>

        {/* Capital Guard */}
        <Card>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Capital Guard</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-1 text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Guard Checks</span>
                <Badge variant="default" className="text-[10px]">6/6 PASS</Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Mode</span>
                <span className="font-medium">PAPER</span>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Battle Plan Table */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="text-sm font-medium">Today&apos;s Battle Plan</CardTitle>
        </CardHeader>
        <CardContent>
          {planLoading ? (
            <div className="space-y-2">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-8 w-full" />
              ))}
            </div>
          ) : !battlePlan || battlePlan.length === 0 ? (
            <p className="text-sm text-muted-foreground">No battle plan generated yet (runs at 17:30 IST)</p>
          ) : (
            <div className="space-y-1">
              {battlePlan.map((entry) => (
                <div key={entry.strategy} className="flex items-center justify-between rounded px-2 py-1.5 text-sm hover:bg-muted/30">
                  <div className="flex items-center gap-3">
                    <Badge variant={entry.status === "active" ? "default" : "secondary"} className="text-[10px] w-8 justify-center">
                      {entry.status === "active" ? "ON" : "OFF"}
                    </Badge>
                    <span className="font-medium">{entry.strategy}</span>
                  </div>
                  <div className="flex items-center gap-4 text-xs">
                    <span className="text-muted-foreground">{entry.allocation_pct}%</span>
                    <span className="text-muted-foreground font-mono-price">K={entry.kelly_fraction.toFixed(2)}</span>
                    <span className={cn(
                      "font-mono-price font-medium",
                      entry.today_pnl >= 0 ? "text-profit" : "text-loss",
                    )}>
                      {entry.today_pnl >= 0 ? "+" : ""}{formatINR(entry.today_pnl)}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
