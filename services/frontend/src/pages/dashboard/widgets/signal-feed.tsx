/**
 * Signal Feed Widget — real-time feed of AI trading signals with reasoning.
 * Uses ML inference API for real signal data.
 */
import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { ScrollArea } from "@/components/ui/scroll-area";
import { Badge } from "@/components/ui/badge";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { SignalReasoning, type SignalData } from "@/components/trading/signal-reasoning";
import { mlApi, type InferenceRecord } from "@/api/endpoints/ml";
import { strategiesApi } from "@/lib/api";

/** Convert ML inference record to SignalData for rendering */
function inferenceToSignal(rec: InferenceRecord, idx: number, strategyName: string): SignalData {
  return {
    id: `inf-${idx}-${rec.timestamp}`,
    symbol: rec.symbol,
    direction: rec.signal === "HOLD" ? "BUY" : rec.signal,
    confidence: rec.final_confidence,
    timestamp: new Date(rec.timestamp).getTime(),
    strategy: strategyName,
    acted: rec.quantity > 0,
    indicators: [
      { name: "Model Score", value: rec.model_score, weight: 0.4 },
      { name: "Anomaly", value: rec.anomaly_penalty, weight: 0.15 },
      { name: "Drift", value: rec.drift_penalty, weight: 0.15 },
      { name: "Regime", value: rec.regime_penalty, weight: 0.15 },
      { name: "Correlation", value: rec.correlation_penalty, weight: 0.15 },
    ],
    regime: rec.regime_penalty < 0.3 ? "trending" : rec.regime_penalty < 0.7 ? "ranging" : "mean-reverting",
    anomalyScore: rec.anomaly_penalty * 5, // scale to 0-5 range
    mlPenalty: rec.final_confidence,
  };
}

export function SignalFeed() {
  const [filter, setFilter] = useState<string>("all");

  // Get first active strategy to fetch its inferences
  const { data: strategiesRes } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list(),
    staleTime: 30_000,
  });
  const activeStrategy = (strategiesRes?.data ?? []).find((s) => s.enabled);

  const { data: inferenceRes, isLoading } = useQuery({
    queryKey: ["ml-inference", activeStrategy?.id],
    queryFn: () => mlApi.getInferences(activeStrategy!.id, 20),
    enabled: !!activeStrategy?.id,
    staleTime: 15_000,
    refetchInterval: 30_000,
  });

  const signals: SignalData[] = useMemo(() => {
    const records = inferenceRes?.data?.records ?? [];
    const name = activeStrategy?.name ?? "Strategy";
    return records.map((rec, i) => inferenceToSignal(rec, i, name));
  }, [inferenceRes?.data?.records, activeStrategy?.name]);

  const filtered = filter === "all"
    ? signals
    : filter === "acted"
      ? signals.filter((s) => s.acted)
      : signals.filter((s) => !s.acted);

  return (
    <div className="flex h-full flex-col gap-2">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Badge variant="outline" className="text-[10px]">
            {signals.length} signals
          </Badge>
        </div>
        <Select value={filter} onValueChange={setFilter}>
          <SelectTrigger className="h-6 w-24 text-[11px]">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value="all" className="text-xs">All</SelectItem>
            <SelectItem value="acted" className="text-xs">Acted</SelectItem>
            <SelectItem value="skipped" className="text-xs">Skipped</SelectItem>
          </SelectContent>
        </Select>
      </div>
      <ScrollArea className="flex-1">
        <div className="space-y-1">
          {isLoading ? (
            <div className="space-y-2 py-2">
              <Skeleton className="h-12 w-full" />
              <Skeleton className="h-12 w-full" />
            </div>
          ) : filtered.length === 0 ? (
            <p className="py-4 text-center text-sm text-muted-foreground">
              {signals.length === 0 ? "No signals yet — deploy a strategy to generate signals" : "No signals match filter"}
            </p>
          ) : (
            filtered.map((signal) => (
              <SignalReasoning key={signal.id} signal={signal} />
            ))
          )}
        </div>
      </ScrollArea>
    </div>
  );
}
