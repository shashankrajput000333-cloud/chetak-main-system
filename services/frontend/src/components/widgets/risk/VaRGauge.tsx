import { GaugeChart } from "@/components/charts/GaugeChart";
import { useRiskMetrics } from "@/hooks/queries/useRisk";

const VAR_THRESHOLDS = [
  { value: 0, color: "var(--color-profit)" },   // Green: < 2%
  { value: 2, color: "#f59e0b" },                // Amber: 2-5%
  { value: 5, color: "var(--color-loss)" },       // Red: > 5%
];

/**
 * VaRGauge -- Semi-circular gauge showing daily Value at Risk.
 *
 * Green zone < 2%, Yellow 2-5%, Red > 5%.
 * Shows current VaR percentage with 95% confidence label.
 * Data from useRiskMetrics() (refreshed every 5s).
 */
export function VaRGauge() {
  const { data, isLoading, error, refetch } = useRiskMetrics();

  const metrics = data as
    | { var_pct?: number; var_confidence?: number }
    | undefined;

  const varPct = metrics?.var_pct ?? 0;
  const confidence = metrics?.var_confidence ?? 95;

  return (
    <div className="p-3 h-full" data-testid="var-gauge">
      <GaugeChart
        value={varPct}
        min={0}
        max={10}
        thresholds={VAR_THRESHOLDS}
        label={`${confidence}% Confidence`}
        format={(v) => `${v.toFixed(2)}%`}
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        onRetry={() => refetch()}
        heightClass="h-40"
      />
    </div>
  );
}
