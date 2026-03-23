import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";
import {
  RegimeShadedChart,
  type RegimeShadedDataPoint,
} from "@/components/charts/RegimeShadedChart";

interface RegimeEquityWidgetProps {
  strategyId: string;
}

/**
 * RegimeEquityWidget -- Equity curve with regime-colored background shading.
 *
 * Wraps the existing RegimeShadedChart, wiring data from the
 * strategy regime-performance API endpoint.
 */
export function RegimeEquityWidget({ strategyId }: RegimeEquityWidgetProps) {
  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["strategies", strategyId, "regime-equity"],
    queryFn: () =>
      api
        .get(`/strategies/${strategyId}/regime-performance`)
        .then((r) => r.data),
    enabled: !!strategyId,
    staleTime: 60_000,
  });

  // Transform API response to RegimeShadedChart format
  const chartData: RegimeShadedDataPoint[] = Array.isArray(data?.equity_curve)
    ? data.equity_curve.map(
        (d: { date: string; value: number; regime: string }) => ({
          date: d.date,
          value: d.value,
          regime: d.regime,
        }),
      )
    : Array.isArray(data)
      ? data.map(
          (d: { date: string; value: number; regime: string }) => ({
            date: d.date,
            value: d.value,
            regime: d.regime ?? "NORMAL",
          }),
        )
      : [];

  return (
    <div data-testid="regime-equity-widget">
      <RegimeShadedChart
        data={chartData}
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        onRetry={() => refetch()}
        heightClass="h-64"
      />
    </div>
  );
}
