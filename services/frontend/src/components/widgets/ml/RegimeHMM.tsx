import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend,
} from "recharts";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import { useRegimeState } from "@/hooks/queries/useMLPipeline";
import { REGIME_CONFIG } from "@/lib/constants";

interface RegimeSymbolState {
  symbol: string;
  regime: string;
  confidence: number;
  hurst?: number | null;
  updated_at?: number;
}

/** Regime keys in display order */
const REGIME_KEYS = [
  "TRENDING_UP",
  "TRENDING_DOWN",
  "LOW_VOL",
  "HIGH_VOL",
  "CRISIS",
] as const;

/**
 * Aggregate per-symbol regime states into a stacked probability distribution.
 * Each row represents a "time slice" (one per symbol sorted by update time).
 * Values are the proportion of symbols in each regime state.
 */
function buildStackedData(
  symbols: RegimeSymbolState[],
): Array<Record<string, string | number>> {
  if (symbols.length === 0) return [];

  // Sort by updated_at for time-based display
  const sorted = [...symbols].sort(
    (a, b) => (a.updated_at ?? 0) - (b.updated_at ?? 0),
  );

  // Calculate regime distribution per symbol
  // Each symbol contributes a data point showing its regime as probability = confidence
  return sorted.map((s) => {
    const row: Record<string, string | number> = {
      label: s.symbol.replace("NSE:", ""),
    };

    // Set the active regime to its confidence, others to near-zero
    for (const key of REGIME_KEYS) {
      if (key === s.regime) {
        row[key] = s.confidence ?? 0.5;
      } else {
        row[key] = 0;
      }
    }

    return row;
  });
}

/**
 * RegimeHMM — Stacked area chart showing HMM regime state probabilities.
 *
 * 5 area fills (one per regime state) using colors from REGIME_CONFIG.
 * Shows how regime distribution changes across symbols/time.
 * Data from useRegimeState() -> /ml/regime-state.
 */
export function RegimeHMM() {
  const { data, isLoading, error, refetch } = useRegimeState();

  const symbols: RegimeSymbolState[] = data?.symbols ?? [];
  const stackedData = buildStackedData(symbols);

  return (
    <div className="p-4 h-full flex flex-col" data-testid="regime-hmm">
      <ChartWrapper
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        isEmpty={stackedData.length === 0}
        onRetry={() => refetch()}
        heightClass="h-full min-h-[200px]"
        testId="regime-hmm-chart"
      >
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={stackedData}
            stackOffset="expand"
            margin={{ top: 8, right: 12, bottom: 4, left: 0 }}
          >
            <CartesianGrid
              strokeDasharray="3 3"
              stroke="var(--color-surface-3)"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              stroke="var(--color-text-muted)"
              fontSize={9}
              tickLine={false}
              axisLine={false}
              angle={-45}
              textAnchor="end"
              height={50}
            />
            <YAxis
              stroke="var(--color-text-muted)"
              fontSize={10}
              tickLine={false}
              axisLine={false}
              width={35}
              tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "var(--color-surface-2)",
                border: "1px solid var(--color-surface-3)",
                borderRadius: "6px",
                fontSize: "11px",
              }}
              formatter={(value: number, name: string) => {
                const config = REGIME_CONFIG[name];
                return [
                  `${(value * 100).toFixed(1)}%`,
                  config?.label ?? name,
                ];
              }}
            />
            <Legend
              verticalAlign="top"
              height={24}
              iconType="rect"
              wrapperStyle={{ fontSize: "10px" }}
              formatter={(value: string) => {
                const config = REGIME_CONFIG[value];
                return config?.label ?? value;
              }}
            />
            {REGIME_KEYS.map((key) => {
              const config = REGIME_CONFIG[key] ?? REGIME_CONFIG.NORMAL;
              return (
                <Area
                  key={key}
                  type="monotone"
                  dataKey={key}
                  stackId="1"
                  stroke={config.color}
                  fill={config.color}
                  fillOpacity={0.6}
                  strokeWidth={1}
                  animationDuration={300}
                />
              );
            })}
          </AreaChart>
        </ResponsiveContainer>
      </ChartWrapper>
    </div>
  );
}
