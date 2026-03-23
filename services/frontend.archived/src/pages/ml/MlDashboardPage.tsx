import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import {
  BrainCircuit, Activity, AlertTriangle, Gauge, TrendingUp, ArrowRight,
} from "lucide-react";
import { CardContent, CardHeader, CardTitle } from "@/components/ui/card";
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
import { CardSpotlight } from "@/components/ui/card-spotlight";
import { Terminal } from "@/components/ui/terminal";
import { StaggeredList } from "@/components/ui/staggered-list";
import { RadialGauge } from "@/components/ui/radial-gauge";
import { cn } from "@/lib/utils";
import { strategiesApi } from "@/lib/api";
import { mlApi } from "@/api/endpoints/ml";
import type {
  MlPipelineStatus,
  DriftFeature,
  InferenceRecord,
  RegimeState,
  RegimeType,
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
      <CardSpotlight>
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
            <span className="font-mono text-xs tabular-nums">{ad.threshold.toFixed(1)}\u03c3</span>
          </div>
        </CardContent>
      </CardSpotlight>

      {/* Drift Monitor */}
      <CardSpotlight>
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
      </CardSpotlight>

      {/* Model Server */}
      <CardSpotlight>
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
      </CardSpotlight>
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
      <StaggeredList staggerMs={40}>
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
                <motion.div
                  className={cn("h-full rounded", color)}
                  initial={{ width: 0 }}
                  animate={{ width: `${Math.max(pct, 2)}%` }}
                  transition={{ duration: 0.4, ease: "easeOut" }}
                />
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
      </StaggeredList>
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
    { label: "\u00d7 Anomaly", value: record.anomaly_penalty },
    { label: "\u00d7 Drift", value: record.drift_penalty },
    { label: "\u00d7 Regime", value: record.regime_penalty },
    { label: "\u00d7 Correlation", value: record.correlation_penalty },
    { label: "= Final", value: record.final_confidence },
  ];

  return (
    <StaggeredList staggerMs={50}>
      {steps.map((step, i) => {
        const isLast = i === steps.length - 1;
        const pct = Math.abs(step.value) * 100;
        return (
          <div key={step.label} className="flex items-center gap-3">
            <span className={cn("w-28 text-sm", isLast && "font-medium")}>{step.label}</span>
            <div className="flex-1 h-4 rounded bg-muted/30">
              <motion.div
                className={cn("h-full rounded", isLast ? "bg-primary" : step.value < 0.8 ? "bg-amber-400" : "bg-profit/60")}
                initial={{ width: 0 }}
                animate={{ width: `${Math.max(pct, 2)}%` }}
                transition={{ duration: 0.4, ease: "easeOut" }}
              />
            </div>
            <span className={cn("w-12 text-right font-mono text-xs tabular-nums", isLast && "font-medium")}>
              {step.value.toFixed(2)}
            </span>
          </div>
        );
      })}
    </StaggeredList>
  );
}

// ─── Penalty Gauge ──────────────────────────────────────────

function PenaltyGaugePanel({ penalty }: { penalty: number }) {
  return (
    <RadialGauge
      value={penalty * 100}
      max={100}
      label="Combined Penalty"
      unit="%"
      size={130}
      strokeWidth={10}
      zones={[
        { upTo: 0.5, color: "var(--color-loss)" },
        { upTo: 0.8, color: "var(--color-primary)" },
        { upTo: 1.0, color: "var(--color-profit)" },
      ]}
    />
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

// ─── Regime State ──────────────────────────────────────────

const REGIME_COLORS: Record<RegimeType, string> = {
  low_vol: "bg-profit/15 text-profit border-profit/30",
  trending: "bg-blue-500/15 text-blue-400 border-blue-500/30",
  high_vol: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  crisis: "bg-loss/15 text-loss border-loss/30",
  unknown: "bg-muted text-muted-foreground border-muted-foreground/30",
};

const REGIME_LABELS: Record<RegimeType, string> = {
  low_vol: "Low Volatility",
  trending: "Trending",
  high_vol: "High Volatility",
  crisis: "Crisis",
  unknown: "Unknown",
};

function RegimeStatePanel({ regimeState }: { regimeState: RegimeState | null }) {
  if (!regimeState) {
    return (
      <p className="py-4 text-center text-sm text-muted-foreground">
        Regime data unavailable
      </p>
    );
  }

  const regime = regimeState.regime;
  const colorClass = REGIME_COLORS[regime] ?? REGIME_COLORS.unknown;
  const label = REGIME_LABELS[regime] ?? regime;

  return (
    <div className="flex items-center gap-4">
      <Badge className={cn("px-3 py-1 text-sm font-medium border", colorClass)}>
        {label}
      </Badge>
      <div className="text-sm text-muted-foreground">
        Confidence:{" "}
        <span className="font-mono tabular-nums font-medium text-foreground">
          {(regimeState.confidence * 100).toFixed(0)}%
        </span>
      </div>
      <div className="text-xs text-muted-foreground ml-auto">
        {new Date(regimeState.timestamp).toLocaleTimeString("en-IN", {
          hour: "2-digit", minute: "2-digit", second: "2-digit",
        })}
      </div>
    </div>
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

  const { data: regimeRes } = useQuery({
    queryKey: ["regime-state"],
    queryFn: () => mlApi.getRegimeState(),
    refetchInterval: 30000,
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
  const regimeState: RegimeState | null = regimeRes?.data ?? null;
  const driftFeatures = driftRes?.data?.features ?? [];
  const inferences = inferenceRes?.data?.records ?? [];
  const overallPenalty = driftRes?.data?.overall_penalty ?? status?.adaptive_sizer?.current_penalty ?? 1.0;

  // Build training log lines from inference data for terminal display
  const terminalLines = inferences.slice(0, 20).map((r) =>
    `[${new Date(r.timestamp).toLocaleTimeString("en-IN")}] ${r.symbol} | score=${r.model_score.toFixed(2)} penalty=${r.final_confidence.toFixed(2)} → ${r.signal} x${r.quantity}`
  );

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <motion.h1
          className="flex items-center gap-2 text-2xl font-semibold"
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
        >
          <BrainCircuit className="h-6 w-6" /> ML Dashboard
        </motion.h1>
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

      {/* Regime State */}
      <CardSpotlight>
        <CardHeader className="pb-2">
          <CardTitle className="flex items-center gap-2 text-sm font-medium">
            <TrendingUp className="h-4 w-4" /> Market Regime
          </CardTitle>
        </CardHeader>
        <CardContent>
          <RegimeStatePanel regimeState={regimeState} />
        </CardContent>
      </CardSpotlight>

      {/* Drift + Penalty Gauge */}
      <div className="grid gap-6 lg:grid-cols-3">
        <CardSpotlight className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm font-medium">
              <Activity className="h-4 w-4" /> Feature Drift (PSI)
            </CardTitle>
          </CardHeader>
          <CardContent>
            <DriftBarChart features={driftFeatures} />
          </CardContent>
        </CardSpotlight>

        <CardSpotlight>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-sm font-medium">
              <Gauge className="h-4 w-4" /> Penalty Gauge
            </CardTitle>
          </CardHeader>
          <CardContent className="flex items-center justify-center">
            <PenaltyGaugePanel penalty={overallPenalty} />
          </CardContent>
        </CardSpotlight>
      </div>

      {/* Terminal + Confidence Waterfall side by side */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Training/Inference Terminal */}
        <div>
          <Terminal
            lines={terminalLines}
            title="Inference Log"
            maxHeight={220}
          />
        </div>

        {/* Confidence Waterfall */}
        <CardSpotlight>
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
        </CardSpotlight>
      </div>

      {/* Inference Log Table */}
      <CardSpotlight>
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
      </CardSpotlight>
    </div>
  );
}
