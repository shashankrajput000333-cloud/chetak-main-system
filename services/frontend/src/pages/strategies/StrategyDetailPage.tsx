import { useParams, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { strategiesApi, tradingApi } from "@/lib/api";
import { mlApi, type InferenceRecord } from "@/api/endpoints/ml";
import { analyticsApi } from "@/api/endpoints/analytics";
import type { Strategy, Position } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { ArrowLeft, Activity, Brain, Gauge, TrendingUp } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import EquityCurve from "@/components/charts/EquityCurve";
import { SparkChart } from "@/components/ui/spark-chart";
import { Progress } from "@/components/ui/progress";
import { SignalReasoning, type SignalData } from "@/components/trading/signal-reasoning";

export default function StrategyDetailPage() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();

  const { data: strategyRes, isLoading } = useQuery({
    queryKey: ["strategy", id],
    queryFn: () => strategiesApi.get(id!),
    enabled: !!id,
  });
  const { data: positionsRes } = useQuery({
    queryKey: ["positions"],
    queryFn: () => tradingApi.listPositions(),
  });
  const { data: inferenceRes } = useQuery({
    queryKey: ["ml-inference", id],
    queryFn: () => mlApi.getInferences(id!, 20),
    enabled: !!id,
    staleTime: 15_000,
  });
  const { data: driftRes } = useQuery({
    queryKey: ["ml-drift", id],
    queryFn: () => mlApi.getDrift(id!),
    enabled: !!id,
    staleTime: 30_000,
  });
  const { data: metricsRes } = useQuery({
    queryKey: ["strategy-metrics", id],
    queryFn: () => strategiesApi.getMetrics(id!),
    enabled: !!id,
    staleTime: 30_000,
  });
  const { data: byStrategyRes } = useQuery({
    queryKey: ["analytics-by-strategy"],
    queryFn: () => analyticsApi.getByStrategy(),
    staleTime: 60_000,
  });

  const strategy: Strategy | null = strategyRes?.data ?? null;
  const positions: Position[] = positionsRes?.data ?? [];
  const strategyPositions = strategy
    ? positions.filter((p) => Array.isArray(strategy.symbols) && strategy.symbols.includes(p.symbol))
    : [];

  if (!id) {
    return (
      <div className="p-6">
        <p className="text-destructive">Invalid strategy ID</p>
        <Button variant="outline" onClick={() => navigate("/strategies")} className="mt-4">
          Back to Strategies
        </Button>
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-10 w-80" />
        <Skeleton className="h-48 w-full" />
        <Skeleton className="h-60 w-full" />
      </div>
    );
  }

  if (!strategy) {
    return (
      <div className="space-y-4">
        <p className="text-muted-foreground">Strategy not found</p>
        <Button variant="outline" onClick={() => navigate("/strategies")}>
          <ArrowLeft className="mr-2 h-4 w-4" />
          Back to Strategies
        </Button>
      </div>
    );
  }

  const records = inferenceRes?.data?.records ?? [];
  const avgConf = records.length > 0
    ? Math.round(records.reduce((s: number, r: InferenceRecord) => s + r.final_confidence, 0) / records.length * 100)
    : 0;
  const penalty = driftRes?.data?.overall_penalty ?? 0;
  const regime = penalty < 0.3 ? "Low Drift" : penalty < 0.7 ? "Moderate" : "High Drift";
  const stMetrics = (byStrategyRes?.strategies ?? []).find((s: { strategy_id: string }) => s.strategy_id === id);
  const pnl = stMetrics?.total_pnl ?? metricsRes?.data?.total_pnl ?? 0;
  const spark = Array.from({ length: 7 }, (_, i) => (pnl / 7) * (i + 1));
  const status = strategy.status ?? (strategy.enabled ? "active" : "stopped");

  return (
    <div className="space-y-6">
      {/* Header (read-only — no deploy/pause/resume/undeploy buttons) */}
      <div className="flex items-center gap-3 flex-wrap">
        <Button variant="ghost" size="icon" onClick={() => navigate("/strategies")}>
          <ArrowLeft className="h-5 w-5" />
        </Button>
        <div>
          <h1 className="text-xl font-semibold">{strategy.name}</h1>
          <p className="text-sm text-muted-foreground capitalize">
            {(strategy.strategy_type ?? strategy.type ?? "—").replace(/_/g, " ")}
          </p>
        </div>
        <Badge variant={status === "active" ? "default" : "secondary"}>
          {status}
        </Badge>
        <div className="flex items-center gap-1.5 ml-2" title="Average signal confidence">
          <Gauge className="h-3.5 w-3.5 text-muted-foreground" />
          <Progress value={avgConf} className="h-1.5 w-16" />
          <span className="text-xs font-mono text-muted-foreground">{avgConf}%</span>
        </div>
        <Badge variant="outline" className="gap-1 text-[10px]">
          <Brain className="h-3 w-3" />
          {regime}
        </Badge>
        <div className="flex items-center gap-1" title="7-day P&L trend">
          <TrendingUp className="h-3 w-3 text-muted-foreground" />
          <SparkChart data={spark} width={60} height={20} color="auto" />
        </div>
      </div>

      <Separator />

      {/* Config */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Configuration</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <dt className="text-xs font-medium uppercase text-muted-foreground">Symbols</dt>
              <dd className="mt-1 flex flex-wrap gap-1">
                {Array.isArray(strategy.symbols) ? strategy.symbols.map((sym) => (
                  <Badge key={sym} variant="secondary">{sym}</Badge>
                )) : <span className="text-muted-foreground">—</span>}
              </dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-xs font-medium uppercase text-muted-foreground">Parameters</dt>
              <dd className="mt-1">
                <pre className="overflow-x-auto rounded-lg bg-muted/50 p-3 text-sm">
                  {JSON.stringify(strategy.params ?? strategy.parameters ?? {}, null, 2)}
                </pre>
              </dd>
            </div>
          </dl>
        </CardContent>
      </Card>

      {/* Equity Curve */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">P&L Curve</CardTitle>
        </CardHeader>
        <CardContent>
          {strategyPositions.length > 0 ? (
            <EquityCurve
              data={strategyPositions.map((p, i) => ({
                time: new Date(Date.now() - (strategyPositions.length - i) * 86400000)
                  .toISOString()
                  .slice(0, 10),
                value: p.pnl ?? 0,
              }))}
              height={240}
            />
          ) : (
            <div className="flex h-48 flex-col items-center justify-center gap-2 rounded-lg bg-muted/30 text-muted-foreground">
              <Activity className="h-8 w-8 opacity-40" />
              <span className="text-sm">No P&L data available yet</span>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Positions */}
      <Card>
        <CardHeader>
          <CardTitle className="text-sm font-medium">Active Positions</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Symbol</TableHead>
                <TableHead>Side</TableHead>
                <TableHead className="text-right">Qty</TableHead>
                <TableHead className="text-right">Avg Entry</TableHead>
                <TableHead className="text-right">LTP</TableHead>
                <TableHead className="text-right">P&L</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {strategyPositions.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                    No active positions
                  </TableCell>
                </TableRow>
              ) : strategyPositions.map((p) => {
                const posPnl = p.pnl ?? 0;
                return (
                  <TableRow key={p.symbol}>
                    <TableCell className="font-medium">{p.symbol}</TableCell>
                    <TableCell>
                      <span className={p.side === "long" ? "text-profit font-medium" : "text-loss font-medium"}>
                        {p.side}
                      </span>
                    </TableCell>
                    <TableCell className="text-right font-mono">{p.quantity}</TableCell>
                    <TableCell className="text-right font-mono">{p.avg_price ?? "—"}</TableCell>
                    <TableCell className="text-right font-mono">{p.ltp ?? "—"}</TableCell>
                    <TableCell className={cn("text-right font-mono font-medium", posPnl >= 0 ? "text-profit" : "text-loss")}>
                      {posPnl >= 0 ? "+" : ""}{formatINR(posPnl)}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Signal History with AI Reasoning */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <Brain className="h-4 w-4 text-muted-foreground" />
            Signal History
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          {records.length === 0 ? (
            <div className="flex h-24 items-center justify-center text-sm text-muted-foreground">
              No signals recorded yet
            </div>
          ) : (
            records.slice(0, 10).map((rec: InferenceRecord, idx: number) => {
              const sig: SignalData = {
                id: `sig-${id}-${idx}`,
                symbol: rec.symbol,
                direction: rec.signal === "HOLD" ? "BUY" : rec.signal,
                confidence: rec.final_confidence,
                timestamp: new Date(rec.timestamp).getTime(),
                strategy: strategy.name,
                acted: rec.quantity > 0,
                indicators: [
                  { name: "Model Score", value: rec.model_score, weight: 0.4 },
                  { name: "Anomaly Penalty", value: rec.anomaly_penalty, weight: 0.15 },
                  { name: "Drift Penalty", value: rec.drift_penalty, weight: 0.15 },
                  { name: "Regime Penalty", value: rec.regime_penalty, weight: 0.15 },
                  { name: "Correlation", value: rec.correlation_penalty, weight: 0.15 },
                ],
                regime: rec.regime_penalty < 0.3 ? "trending" : rec.regime_penalty < 0.7 ? "ranging" : "mean-reverting",
                anomalyScore: rec.anomaly_penalty * 5,
                mlPenalty: rec.final_confidence,
              };
              return <SignalReasoning key={sig.id} signal={sig} />;
            })
          )}
        </CardContent>
      </Card>

      {/* Glass Cockpit notice */}
      <p className="text-center text-xs text-muted-foreground">
        Use AI Chat to deploy, pause, resume, or undeploy this strategy
      </p>
    </div>
  );
}
