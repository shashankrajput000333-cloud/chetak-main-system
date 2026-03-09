import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  CheckCircle,
  Clock,
  Search,
} from "lucide-react";
import { mlApi } from "@/api/endpoints/ml";
import { strategiesApi } from "@/api/endpoints/strategies";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { LoadingSkeleton } from "@/components/feedback/loading-skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { formatTimeAgo, formatPercent } from "@/lib/formatters";

function psiColor(psi: number): string {
  if (psi < 0.1) return "var(--color-profit)";
  if (psi <= 0.25) return "var(--color-warn)";
  return "var(--color-loss)";
}

function psiLabel(psi: number): string {
  if (psi < 0.1) return "Stable";
  if (psi <= 0.25) return "Warning";
  return "Drifted";
}

export function DriftMonitorTab() {
  const [selectedStrategy, setSelectedStrategy] = useState<string | null>(null);

  const { data: strategies, isLoading: strategiesLoading } = useQuery({
    queryKey: ["strategies"],
    queryFn: () => strategiesApi.list().then((r) => r.data),
  });

  const { data: drift, isLoading: driftLoading } = useQuery({
    queryKey: ["ml-drift", selectedStrategy],
    queryFn: () => mlApi.getDrift(selectedStrategy!).then((r) => r.data),
    enabled: !!selectedStrategy,
    refetchInterval: 30_000,
  });

  const { data: inference, isLoading: inferenceLoading } = useQuery({
    queryKey: ["ml-inference", selectedStrategy],
    queryFn: () =>
      mlApi.getInference(selectedStrategy!, 20).then((r) => r.data),
    enabled: !!selectedStrategy,
    refetchInterval: 15_000,
  });

  return (
    <div className="space-y-4 pt-4">
      {/* Strategy selector */}
      <Card>
        <CardHeader className="py-3">
          <CardTitle className="text-sm font-medium flex items-center gap-2">
            <Search size={16} className="text-[var(--color-text-muted)]" />
            Select Strategy
          </CardTitle>
        </CardHeader>
        <CardContent>
          {strategiesLoading ? (
            <LoadingSkeleton rows={2} />
          ) : !strategies || strategies.length === 0 ? (
            <p className="text-sm text-[var(--color-text-muted)]">
              No strategies found
            </p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {strategies.map((s) => (
                <Button
                  key={s.id}
                  size="sm"
                  variant={
                    selectedStrategy === (s.strategy_id ?? s.id)
                      ? "default"
                      : "outline"
                  }
                  onClick={() => setSelectedStrategy(s.strategy_id ?? s.id)}
                  className="text-xs"
                >
                  {s.name}
                </Button>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {!selectedStrategy && (
        <EmptyState
          icon={<Activity size={32} />}
          title="Select a strategy"
          description="Choose a strategy above to view its drift status and inference records"
        />
      )}

      {/* Drift status */}
      {selectedStrategy && (
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium flex items-center gap-2">
              <Activity size={16} className="text-[var(--color-info)]" />
              Drift Status
            </CardTitle>
          </CardHeader>
          <CardContent>
            {driftLoading ? (
              <LoadingSkeleton rows={3} />
            ) : !drift ? (
              <EmptyState
                title="No drift data"
                description="Drift monitor has not analyzed this strategy yet"
              />
            ) : (
              <div className="space-y-3">
                <div className="flex items-center gap-4">
                  <div className="flex items-center gap-2">
                    {drift.is_drifted ? (
                      <AlertTriangle
                        size={18}
                        style={{ color: "var(--color-loss)" }}
                      />
                    ) : (
                      <CheckCircle
                        size={18}
                        style={{ color: "var(--color-profit)" }}
                      />
                    )}
                    <span className="text-sm font-medium text-[var(--color-text-primary)]">
                      {drift.is_drifted ? "Drift Detected" : "No Drift"}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-xs text-[var(--color-text-secondary)]">
                      PSI:
                    </span>
                    <span
                      className="text-sm font-mono font-semibold"
                      style={{ color: psiColor(drift.psi_score) }}
                    >
                      {drift.psi_score.toFixed(4)}
                    </span>
                    <Badge
                      variant="outline"
                      className="text-[10px] ml-1"
                      style={{
                        color: psiColor(drift.psi_score),
                        borderColor: psiColor(drift.psi_score),
                      }}
                    >
                      {psiLabel(drift.psi_score)}
                    </Badge>
                  </div>
                  <div className="flex items-center gap-1.5 text-xs text-[var(--color-text-secondary)]">
                    <Clock size={12} />
                    {formatTimeAgo(drift.last_checked)}
                  </div>
                </div>

                {drift.drifted_features.length > 0 && (
                  <div>
                    <p className="text-xs text-[var(--color-text-muted)] mb-1.5">
                      Drifted Features:
                    </p>
                    <div className="flex flex-wrap gap-1.5">
                      {drift.drifted_features.map((f) => (
                        <Badge
                          key={f}
                          variant="outline"
                          className="text-[11px] text-[var(--color-loss)] border-[var(--color-loss)]/30"
                        >
                          {f}
                        </Badge>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Inference records */}
      {selectedStrategy && (
        <Card>
          <CardHeader className="py-3">
            <CardTitle className="text-sm font-medium">
              Recent Inference Records
            </CardTitle>
          </CardHeader>
          <CardContent>
            {inferenceLoading ? (
              <LoadingSkeleton rows={5} />
            ) : !inference || inference.length === 0 ? (
              <EmptyState
                title="No inference records"
                description="No predictions have been made for this strategy yet"
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-[var(--color-surface-3)]">
                      <th className="text-left py-2 px-2 text-[var(--color-text-muted)] font-medium">
                        Time
                      </th>
                      <th className="text-left py-2 px-2 text-[var(--color-text-muted)] font-medium">
                        Symbol
                      </th>
                      <th className="text-right py-2 px-2 text-[var(--color-text-muted)] font-medium">
                        Prediction
                      </th>
                      <th className="text-right py-2 px-2 text-[var(--color-text-muted)] font-medium">
                        Confidence
                      </th>
                      <th className="text-left py-2 px-2 text-[var(--color-text-muted)] font-medium">
                        Model
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {inference.map((rec, i) => (
                      <tr
                        key={i}
                        className="border-b border-[var(--color-surface-2)] hover:bg-[var(--color-surface-1)]"
                      >
                        <td className="py-1.5 px-2 text-[var(--color-text-secondary)] font-mono">
                          {formatTimeAgo(rec.timestamp)}
                        </td>
                        <td className="py-1.5 px-2 text-[var(--color-text-primary)] font-mono">
                          {rec.symbol}
                        </td>
                        <td className="py-1.5 px-2 text-right font-mono">
                          <span
                            style={{
                              color:
                                rec.prediction > 0
                                  ? "var(--color-profit)"
                                  : rec.prediction < 0
                                    ? "var(--color-loss)"
                                    : "var(--color-text-secondary)",
                            }}
                          >
                            {rec.prediction > 0 ? "+" : ""}
                            {rec.prediction.toFixed(4)}
                          </span>
                        </td>
                        <td className="py-1.5 px-2 text-right font-mono text-[var(--color-text-primary)]">
                          {formatPercent(rec.confidence * 100)}
                        </td>
                        <td className="py-1.5 px-2 text-[var(--color-text-secondary)]">
                          {rec.model_version}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
