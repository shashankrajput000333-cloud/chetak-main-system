import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { CardSpotlight } from "@/components/ui/card-spotlight";
import { StaggeredList } from "@/components/ui/staggered-list";
import { NumberTicker } from "@/components/ui/number-ticker";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import api from "@/api/client";

interface TrainingStatusResponse {
  downloads?: { status: string; last_run?: string; symbols_count?: number };
  features?: { status: string; last_run?: string; feature_count?: number };
  training?: { status: string; last_run?: string; models_trained?: number };
  walk_forward?: { status: string; last_run?: string; folds_complete?: number };
}

interface BattlePlanResponse {
  regime?: { current: string; confidence: number };
  allocations?: { strategy_id: string; allocation_pct: number; kelly_fraction: number; status: string; today_pnl: number }[];
  meta_labeler?: { accuracy: number; gate_rate: number };
  position_sizing?: { method: string; base_risk_pct: number };
}

interface ReportCardResponse {
  strategy_performance?: { strategy_id: string; total_pnl: number; days_traded: number }[];
  daily_pnl?: { date: string; pnl: number }[];
}

export default function AutonomousHubPage() {
  const { data: training, isLoading: trainLoading } = useQuery<TrainingStatusResponse>({
    queryKey: ["autonomous-training"],
    queryFn: async () => {
      try { return (await api.get("/autonomous/training-status")).data; }
      catch { return {}; }
    },
    staleTime: 30_000,
    refetchInterval: 30_000,
  });

  const { data: battlePlan, isLoading: planLoading } = useQuery<BattlePlanResponse>({
    queryKey: ["autonomous-battle-plan"],
    queryFn: async () => {
      try { return (await api.get("/autonomous/battle-plan")).data; }
      catch { return {}; }
    },
    staleTime: 60_000,
  });

  const { data: reportCard, isLoading: rcLoading } = useQuery<ReportCardResponse>({
    queryKey: ["autonomous-report-card"],
    queryFn: async () => {
      try { return (await api.get("/autonomous/report-card")).data; }
      catch { return {}; }
    },
    staleTime: 60_000,
  });

  const trainingStatus = training?.training?.status ?? "idle";
  const allocations = battlePlan?.allocations ?? [];
  const strategies = reportCard?.strategy_performance ?? [];
  const totalPnl = strategies.reduce((sum, s) => sum + (s.total_pnl ?? 0), 0);
  const positiveCount = strategies.filter(s => s.total_pnl > 0).length;

  return (
    <div className="space-y-4" data-testid="autonomous-hub-page">
      <motion.div
        initial={{ opacity: 0, y: -8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3 }}
      >
        <h1 className="text-2xl font-semibold">Autonomous Hub</h1>
        <p className="text-sm text-muted-foreground">
          Self-learning pipeline overview and daily battle plan
        </p>
      </motion.div>

      {/* Top row */}
      <div className="grid gap-4 md:grid-cols-3">
        {/* Training Pipeline */}
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.06 }}
        >
        <CardSpotlight>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Training Pipeline</CardTitle>
          </CardHeader>
          <CardContent>
            {trainLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : (
              <div className="space-y-2">
                <Badge variant={trainingStatus === "idle" ? "secondary" : "default"}>
                  {trainingStatus.toUpperCase()}
                </Badge>
                <div className="grid grid-cols-2 gap-2 text-xs text-muted-foreground">
                  <div>
                    <span>Downloads</span>
                    <p className="font-medium text-foreground">{training?.downloads?.status ?? "idle"}</p>
                  </div>
                  <div>
                    <span>Features</span>
                    <p className="font-medium text-foreground">{training?.features?.feature_count ?? 0} computed</p>
                  </div>
                  <div>
                    <span>Models</span>
                    <p className="font-medium text-foreground">{training?.training?.models_trained ?? 0} trained</p>
                  </div>
                  <div>
                    <span>Walk-Forward</span>
                    <p className="font-medium text-foreground">{training?.walk_forward?.folds_complete ?? 0} folds</p>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </CardSpotlight>
        </motion.div>

        {/* Report Card */}
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.12 }}
        >
        <CardSpotlight>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Report Card</CardTitle>
          </CardHeader>
          <CardContent>
            {rcLoading ? (
              <Skeleton className="h-16 w-full" />
            ) : (
              <div className="grid grid-cols-2 gap-2 text-sm">
                <div>
                  <span className="text-xs text-muted-foreground">Strategies</span>
                  <p className="font-mono-price font-semibold">{strategies.length}</p>
                </div>
                <div>
                  <span className="text-xs text-muted-foreground">Profitable</span>
                  <p className="font-mono-price font-semibold text-profit">{positiveCount}/{strategies.length}</p>
                </div>
                <div>
                  <span className="text-xs text-muted-foreground">Total P&L</span>
                  <p className={cn("font-mono-price font-semibold", totalPnl >= 0 ? "text-profit" : "text-loss")}>
                    {totalPnl >= 0 ? "+" : ""}<NumberTicker value={totalPnl} formatter={(v) => formatINR(v)} />
                  </p>
                </div>
                <div>
                  <span className="text-xs text-muted-foreground">Meta Labeler</span>
                  <p className="font-mono-price font-semibold">
                    {battlePlan?.meta_labeler?.accuracy ? `${(battlePlan.meta_labeler.accuracy * 100).toFixed(0)}%` : "N/A"}
                  </p>
                </div>
              </div>
            )}
          </CardContent>
        </CardSpotlight>
        </motion.div>

        {/* Capital Guard + Regime */}
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.18 }}
        >
        <CardSpotlight>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Regime & Guard</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="space-y-2 text-sm">
              <div className="flex justify-between">
                <span className="text-muted-foreground">Regime</span>
                <Badge variant="outline">{battlePlan?.regime?.current ?? "unknown"}</Badge>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Confidence</span>
                <span className="font-mono-price">{((battlePlan?.regime?.confidence ?? 0) * 100).toFixed(0)}%</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Sizing</span>
                <span className="font-medium">{battlePlan?.position_sizing?.method ?? "micro"}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-muted-foreground">Mode</span>
                <Badge variant="default" className="text-[10px]">PAPER</Badge>
              </div>
            </div>
          </CardContent>
        </CardSpotlight>
        </motion.div>
      </div>

      {/* Battle Plan Table */}
      <CardSpotlight>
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
          ) : allocations.length === 0 ? (
            <p className="text-sm text-muted-foreground">No battle plan generated yet (runs at 17:30 IST)</p>
          ) : (
            <StaggeredList staggerMs={50} durationMs={250}>
              {allocations.map((entry) => (
                <div key={entry.strategy_id} className="flex items-center justify-between rounded px-2 py-1.5 text-sm hover:bg-muted/30">
                  <div className="flex items-center gap-3">
                    <Badge variant={entry.status === "active" ? "default" : "secondary"} className="text-[10px] w-8 justify-center">
                      {entry.status === "active" ? "ON" : "OFF"}
                    </Badge>
                    <span className="font-medium">{entry.strategy_id}</span>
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
            </StaggeredList>
          )}
        </CardContent>
      </CardSpotlight>

      {/* Strategy Performance from Report Card */}
      {strategies.length > 0 && (
        <CardSpotlight>
          <CardHeader className="pb-3">
            <CardTitle className="text-sm font-medium">Strategy Performance</CardTitle>
          </CardHeader>
          <CardContent>
            <StaggeredList staggerMs={40}>
              {strategies.slice(0, 15).map((s) => (
                <div key={s.strategy_id} className="flex items-center justify-between rounded px-2 py-1.5 text-sm hover:bg-muted/30">
                  <span className="font-medium">{s.strategy_id}</span>
                  <div className="flex items-center gap-4 text-xs">
                    <span className="text-muted-foreground">{s.days_traded}d</span>
                    <span className={cn(
                      "font-mono-price font-medium min-w-[80px] text-right",
                      s.total_pnl >= 0 ? "text-profit" : "text-loss",
                    )}>
                      {s.total_pnl >= 0 ? "+" : ""}{formatINR(s.total_pnl)}
                    </span>
                  </div>
                </div>
              ))}
            </StaggeredList>
          </CardContent>
        </CardSpotlight>
      )}
    </div>
  );
}
