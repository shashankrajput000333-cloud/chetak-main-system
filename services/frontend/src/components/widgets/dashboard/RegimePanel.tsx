import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { useRiskMetrics, useRegime } from "@/hooks/queries/useRisk";
import { REGIME_CONFIG } from "@/lib/constants";
import { cn } from "@/lib/utils";

interface RegimeData {
  regime?: string;
  adx?: number;
  atr_pct?: number;
  hurst?: number;
  sector_phase?: string;
  confidence?: number;
}

function MetricRow({
  label,
  value,
  unit,
  detail,
}: {
  label: string;
  value: string;
  unit?: string;
  detail?: string;
}) {
  return (
    <div className="flex items-center justify-between py-1.5 border-b border-[var(--color-surface-3)] last:border-b-0">
      <span className="text-xs text-[var(--color-text-secondary)]">{label}</span>
      <div className="flex items-center gap-1.5">
        <span className="font-mono text-sm text-[var(--color-text-primary)]">
          {value}
          {unit && (
            <span className="text-[var(--color-text-muted)] text-xs ml-0.5">
              {unit}
            </span>
          )}
        </span>
        {detail && (
          <span className="text-[10px] text-[var(--color-text-muted)]">
            {detail}
          </span>
        )}
      </div>
    </div>
  );
}

function getHurstLabel(hurst: number): string {
  if (hurst > 0.6) return "Trending";
  if (hurst < 0.4) return "Mean-reverting";
  return "Random walk";
}

function getAdxArrow(adx: number): string {
  if (adx > 25) return "\u2191"; // up arrow — strong trend
  if (adx < 15) return "\u2193"; // down arrow — no trend
  return "\u2192"; // right arrow — moderate
}

/**
 * RegimePanel — Market regime badge with supporting indicators.
 * Shows regime state, ADX, ATR%, Hurst exponent, sector rotation phase.
 */
export function RegimePanel() {
  const { data: riskData, isLoading: riskLoading } = useRiskMetrics();
  const { data: regimeData, isLoading: regimeLoading } = useRegime();

  const isLoading = riskLoading || regimeLoading;

  if (isLoading) {
    return (
      <div className="p-4 space-y-3" data-testid="regime-panel-loading">
        <Skeleton className="h-10 w-40 mx-auto bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
        <Skeleton className="h-6 w-full bg-[var(--color-surface-2)]" />
      </div>
    );
  }

  // Merge risk and regime data
  const combined: RegimeData = {
    ...(riskData as Record<string, unknown> | undefined),
    ...(regimeData as Record<string, unknown> | undefined),
  } as RegimeData;

  const regimeName = combined.regime ?? "NORMAL";
  const config = REGIME_CONFIG[regimeName] ?? REGIME_CONFIG.NORMAL;
  const adx = combined.adx ?? 0;
  const atrPct = combined.atr_pct ?? 0;
  const hurst = combined.hurst ?? 0.5;
  const sectorPhase = combined.sector_phase ?? "Unknown";

  const errorState = !riskData && !regimeData;
  if (errorState) {
    return (
      <div
        className="flex items-center justify-center h-full text-[var(--color-text-muted)] text-sm p-4"
        data-testid="regime-panel-error"
      >
        Failed to load regime data
      </div>
    );
  }

  return (
    <div className="p-4 h-full flex flex-col" data-testid="regime-panel">
      {/* Large regime badge */}
      <div className="flex justify-center mb-4">
        <Badge
          className={cn(
            "text-sm px-4 py-1.5 font-semibold tracking-wide",
          )}
          style={{
            backgroundColor: config.bg,
            color: config.color,
            borderColor: config.color,
            borderWidth: "1px",
          }}
          data-testid="regime-badge"
        >
          {config.label}
        </Badge>
      </div>

      {/* Metric rows */}
      <div className="flex-1">
        <MetricRow
          label="ADX"
          value={adx.toFixed(1)}
          detail={getAdxArrow(adx)}
        />
        <MetricRow
          label="ATR%"
          value={atrPct.toFixed(2)}
          unit="%"
        />
        <MetricRow
          label="Hurst"
          value={hurst.toFixed(3)}
          detail={getHurstLabel(hurst)}
        />
        <MetricRow
          label="Sector Phase"
          value={sectorPhase}
        />
      </div>
    </div>
  );
}
