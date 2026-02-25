import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  BrainCircuit, Activity, AlertTriangle, Gauge, TrendingUp, ArrowRight,
} from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { strategiesApi } from "@/lib/api";
import { mlApi } from "@/api/endpoints/ml";
import type {
  MlPipelineStatus,
  DriftFeature,
  InferenceRecord,
} from "@/api/endpoints/ml";
import type { Strategy } from "@/lib/types";

// ─── Pipeline Status Cards ─────────────────────────────────

function PipelineStatusCards({ status }: { status: MlPipelineStatus | null }) {
  if (!status) {
    return (
      <div className="grid gap-4 md:grid-cols-3">
        {[1, 2, 3].map((i) => <Skeleton key={i} className="h-36" />)}
      </div>
    );
  }

  const { anomaly_detector: ad, drift_monitor: dm, model_server: ms } = status;

  return (
    <div className="grid gap-4 md:grid-cols-3">
      {/* Anomaly Detector */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <AlertTriangle className="h-4 w-4" /> Anomaly Detector
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">Status</span>
            <Badge variant={ad.active ? "default" : "secondary"}>
              {ad.active ? "Active" : "Inactive"}
            </Badge>
          </div>
          <div className="space-y-1">
            <div className="flex items-center justify-between text-sm">
              <span className="text-muted-foreground">Warmup</span>
              <span className="font-mono text-xs tabular-nums">
                {ad.warmup_current}/{ad.warmup_required}
              </span>
            </div>
            <Progress value={(ad.warmup_current / Math.max(ad.warmup_required, 1)) * 100} className="h-1.5" />
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">Threshold</span>
            <span className="font-mono text-xs tabular-nums">{ad.threshold.toFixed(1)}σ</span>
          </div>
        </CardContent>
      </Card>

      {/* Drift Monitor */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <Activity className="h-4 w-4" /> Drift Monitor
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2">
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">Status</span>
            <Badge variant={dm.active ? "default" : "secondary"}>
              {dm.active ? "Active" : "Inactive"}
            </Badge>
          </div>
          <div className="flex items-center justify-between text-sm">
            <span className="text-muted-foreground">Reference Set</span>
            <Badge variant={dm.reference_set ? "default" : "outline"}>
              {dm.reference_set ? `${dm.reference_samples} samples` : "Not Set"}
            </Badge>
          </div>
          {!dm.reference_set && (
            <p className="text-xs text-amber-400">
              PSI unavailable without reference data
            </p>
          )}
        </CardContent>
      </Card>

      {/* Model Server */}
      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <BrainCircuit className="h-4 w-4" /> Model Server
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-3">
          {ms.champion ? (
            <div className="rounded-lg bg-muted/50 p-2">
              <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
                <span>Champion</span>
                <Badge variant="default" className="text-[10px] h-4">{ms.champion.version}</Badge>
              </div>
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">{ms.champion.name}</span>
                <span className="font-mono tabular-nums">
                  {(ms.champion.accuracy * 100).toFixed(1)}% <span className="text-xs text-muted-foreground">({ms.champion.predictions})</span>
                </span>
              </div>
            </div>
          ) : (
            <p className="text-sm text-muted-foreground">No champion model loaded</p>
          )}
          {ms.challenger && (
            <div className="rounded-lg bg-muted/50 p-2">
              <div className="flex items-center justify-between text-xs text-muted-foreground mb-1">
                <span>Challenger</span>
                <Badge variant="outline" className="text-[10px] h-4">{ms.challenger.version}</Badge>
              </div>
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium">{ms.challenger.name}</span>
                <span className="font-mono tabular-nums">
                  {(ms.challenger.accuracy * 100).toFixed(1)}% <span className="text-xs text-muted-foreground">({ms.challenger.predictions})</span>
                </span>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

// ─── Feature Drift Chart ────────────────────────────────────

function DriftBarChart({ features }: { features: DriftFeature[] }) {
  if (features.length === 0) {
    return (
      <p className="py-6 text-center text-sm text-muted-foreground">
        No drift data available — deploy a strategy to start monitoring.
      </p>
    );
  }

  const maxPsi = Math.max(...features.map((f) => f.psi), 0.3);

  return (
    <div className="space-y-2">
      {features.map((f) => {
        const pct = (f.psi / maxPsi) * 100;
        const color =
          f.severity === "high" ? "bg-loss" :
          f.severity === "warn" ? "bg-amber-400" :
          "bg-profit";
        return (
          <div key={f.feature} className="flex items-center gap-3">
            <span className="w-28 truncate text-sm">{f.feature}</span>
            <div className="flex-1 h-4 rounded bg-muted/30">
              <div className={cn("h-full rounded", color)} style={{ width: `${Math.max(pct, 2)}%` }} />
            </div>
            <span className={cn(
              "w-14 text-right font-mono text-xs tabular-nums",
              f.severity === "high" ? "text-loss" :
              f.severity === "warn" ? "text-amber-400" :
              "text-muted-foreground",
            )}>
              {f.psi.toFixed(3)}
            </span>
          </div>
        );
      })}
      <div className="flex gap-4 pt-2 text-[10px] text-muted-foreground">
        <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded bg-profit" /> &lt;0.10 OK</span>
        <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded bg-amber-400" /> 0.10-0.25 Warn</span>
        <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded bg-loss" /> &gt;0.25 High</span>
      </div>
    </div>
  );
}

// ─── Confidence Waterfall ───────────────────────────────────

function ConfidenceWaterfall({ record }: { record: InferenceRecord | null }) {
  if (!record) {
    return (
      <p className="py-6 text-center text-sm text-muted-foreground">
        Select or wait for an inference to see the confidence waterfall.
      </p>
    );
  }

  const steps = [
    { label: "Model Score", value: record.model_score },
    { label: "× Anomaly", value: record.anomaly_penalty },
    { label: "× Drift", value: record.drift_penalty },
    { label: "× Regime", value: record.regime_penalty },
    { label: "× Correlation", value: record.correlation_penalty },
    { label: "= Final", value: record.final_confidence },
  ];

  return (
    <div className="space-y-2">
      {steps.map((step, i) => {
        const isLast = i === steps.length - 1;
        const pct = Math.abs(step.value) * 100;
        return (
          <div key={step.label} className="flex items-center gap-3">
            <span className={cn("w-28 text-sm", isLast && "font-medium")}>{step.label}</span>
            <div className="flex-1 h-4 rounded bg-muted/30">
              <div
                className={cn("h-full rounded", isLast ? "bg-primary" : step.value < 0.8 ? "bg-amber-400" : "bg-profit/60")}
                style={{ width: `${Math.max(pct, 2)}%` }}
              />
            </div>
            <span className={cn("w-12 text-right font-mono text-xs tabular-nums", isLast && "font-medium")}>
              {step.value.toFixed(2)}
            </span>
          </div>
        );
      })}
    </div>
  );
}

// ─── Penalty Gauge ──────────────────────────────────────────

function PenaltyGauge({ penalty }: { penalty: number }) {
  const pct = penalty * 100;
  return (
    <div className="flex flex-col items-center py-4">
      <div className="relative h-28 w-28">
        <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90">
          <circle cx="50" cy="50" r="40" fill="none" stroke="var(--color-muted)" strokeWidth="8" />
          <circle
            cx="50" cy="50" r="40" fill="none"
            stroke={pct >= 80 ? "var(--color-profit)" : pct >= 50 ? "var(--color-primary)" : "var(--color-loss)"}
            strokeWidth="8"
            strokeDasharray={`${pct * 2.51} 251`}
            strokeLinecap="round"
          />
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="text-2xl font-bold font-mono tabular-nums">{pct.toFixed(0)}%</span>
        </div>
      </div>
      <span className="mt-2 text-sm text-muted-foreground">Combined Penalty</span>
    </div>
  );
}

// ─── Inference Table ────────────────────────────────────────

function InferenceTable({ records, onSelect }: { records: InferenceRecord[]; onSelect: (r: InferenceRecord) => void }) {
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Time</TableHead>
          <TableHead>Symbol</TableHead>
          <TableHead className="text-right">Score</TableHead>
          <TableHead className="text-right">Anomaly</TableHead>
          <TableHead className="text-right">Drift</TableHead>
          <TableHead className="text-right">Regime</TableHead>
          <TableHead className="text-right">Final</TableHead>
          <TableHead className="text-right">Qty</TableHead>
          <TableHead>Signal</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {records.length === 0 ? (
          <TableRow>
            <TableCell colSpan={9} className="py-8 text-center text-muted-foreground">
              No inferences recorded yet — deploy a strategy to start.
            </TableCell>
          </TableRow>
        ) : records.map((r, i) => (
          <TableRow
            key={i}
            className="cursor-pointer hover:bg-muted/50"
            onClick={() => onSelect(r)}
          >
            <TableCell className="font-mono text-xs text-muted-foreground">
              {new Date(r.timestamp).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}
            </TableCell>
            <TableCell className="font-medium">{r.symbol}</TableCell>
            <TableCell className="text-right font-mono text-xs tabular-nums">
              {r.model_score >= 0 ? "+" : ""}{r.model_score.toFixed(2)}
            </TableCell>
            <TableCell className="text-right font-mono text-xs tabular-nums">{r.anomaly_penalty.toFixed(2)}</TableCell>
            <TableCell className="text-right font-mono text-xs tabular-nums">{r.drift_penalty.toFixed(2)}</TableCell>
            <TableCell className="text-right font-mono text-xs tabular-nums">{r.regime_penalty.toFixed(2)}</TableCell>
            <TableCell className={cn("text-right font-mono text-xs tabular-nums font-medium", r.final_confidence >= 0.7 ? "text-profit" : r.final_confidence >= 0.5 ? "text-amber-400" : "text-loss")}>
              {r.final_confidence.toFixed(2)}
            </TableCell>
            <TableCell className="text-right font-mono text-xs tabular-nums">{r.quantity}</TableCell>
            <TableCell>
              <Badge variant={r.signal === "BUY" ? "default" : r.signal === "SELL" ? "destructive" : "secondary"} className="text-[10px]">
                {r.signal}
              </Badge>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

// ─── Main Page ──────────────────────────────────────────────

export default function MlDashboardPage() {
  const [selectedStrategy, setSelectedStrategy] = useState<string>("");
  const [selectedRecord, setSelectedRecord] = useState<InferenceRecord | null>(null);

  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
  });
  const strategies: Strategy[] = strategiesRes?.data ?? [];

  const { data: statusRes, isLoading: statusLoading } = useQuery({
    queryKey: ["ml-status"],
    queryFn: () => mlApi.getStatus(),
    refetchInterval: 10000,
    retry: 1,
  });

  const { data: driftRes } = useQuery({
    queryKey: ["ml-drift", selectedStrategy],
    queryFn: () => mlApi.getDrift(selectedStrategy),
    enabled: !!selectedStrategy,
    refetchInterval: 15000,
  });

  const { data: inferenceRes } = useQuery({
    queryKey: ["ml-inference", selectedStrategy],
    queryFn: () => mlApi.getInferences(selectedStrategy),
    enabled: !!selectedStrategy,
    refetchInterval: 5000,
  });

  const status: MlPipelineStatus | null = statusRes?.data ?? null;
  const driftFeatures = driftRes?.data?.features ?? [];
  const inferences = inferenceRes?.data?.records ?? [];
  const overallPenalty = driftRes?.data?.overall_penalty ?? status?.adaptive_sizer?.current_penalty ?? 1.0;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="flex items-center gap-2 text-2xl font-semibold">
          <BrainCircuit className="h-6 w-6" /> ML Dashboard
        </h1>
        <div className="flex items-center gap-2">
          <Label className="text-sm text-muted-foreground">Strategy:</Label>
          <Select value={selectedStrategy} onValueChange={setSelectedStrategy}>
            <SelectTrigger className="w-56">
              <SelectValue placeholder="Select strategy" />
            </SelectTrigger>
            <SelectContent>
              {strategies.map((s) => (
                <SelectItem key={s.strategy_id ?? s.id} value={s.strategy_id ?? s.id}>
                  {s.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      {/* Pipeline Status */}
      {statusLoading ? (
        <div className="grid gap-4 md:grid-cols-3">
          {[1, 2, 3].map((i) => <Skeleton key={i} className="h-36" />)}
        </div>
      ) : (
        <PipelineStatusCards status={status} />
      )}

      {/* Drift + Penalty Gauge */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm font-medium">
              <Activity className="h-4 w-4" /> Feature Drift (PSI)
            </CardTitle>
          </CardHeader>
          <CardContent>
            <DriftBarChart features={driftFeatures} />
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm font-medium">
              <Gauge className="h-4 w-4" /> Penalty Gauge
            </CardTitle>
          </CardHeader>
          <CardContent>
            <PenaltyGauge penalty={overallPenalty} />
          </CardContent>
        </Card>
      </div>

      {/* Confidence Waterfall */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <TrendingUp className="h-4 w-4" /> Confidence Waterfall
            {selectedRecord && (
              <span className="ml-2 text-xs text-muted-foreground">
                {selectedRecord.symbol} @ {new Date(selectedRecord.timestamp).toLocaleTimeString("en-IN")}
              </span>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <ConfidenceWaterfall record={selectedRecord ?? inferences[0] ?? null} />
        </CardContent>
      </Card>

      {/* Inference Log */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <ArrowRight className="h-4 w-4" /> Recent Inferences
            {inferences.length > 0 && (
              <span className="text-xs text-muted-foreground">({inferences.length})</span>
            )}
          </CardTitle>
        </CardHeader>
        <CardContent>
          <InferenceTable records={inferences} onSelect={setSelectedRecord} />
        </CardContent>
      </Card>
    </div>
  );
}
