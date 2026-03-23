import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";
import { CandlestickChart, type OHLCVDataPoint, type ChartMarker } from "@/components/charts/CandlestickChart";

interface CandlestickWidgetProps {
  /** Trading symbol (e.g. "NSE:RELIANCE") */
  symbol: string;
  /** OHLCV timeframe */
  timeframe?: string;
  /** Trade fill markers to overlay */
  fills?: Array<{
    time: string;
    side: "BUY" | "SELL";
    price: number;
  }>;
}

/**
 * CandlestickWidget -- Fetches OHLCV data and renders the existing
 * CandlestickChart wrapper with optional entry/exit markers.
 */
export function CandlestickWidget({
  symbol,
  timeframe = "1d",
  fills,
}: CandlestickWidgetProps) {
  const {
    data: ohlcvData,
    isLoading,
    error,
    refetch,
  } = useQuery({
    queryKey: ["ohlcv", symbol, timeframe],
    queryFn: () =>
      api
        .get("/market-data/ohlcv", { params: { symbol, timeframe } })
        .then((r) => r.data),
    enabled: !!symbol,
    staleTime: 60_000,
  });

  // Transform API response to chart format
  const chartData: OHLCVDataPoint[] = Array.isArray(ohlcvData)
    ? ohlcvData.map(
        (d: { ts?: string; date?: string; open: number; high: number; low: number; close: number; volume?: number }) => ({
          time: d.ts ?? d.date ?? "",
          open: d.open,
          high: d.high,
          low: d.low,
          close: d.close,
          volume: d.volume,
        }),
      )
    : [];

  // Convert fills to chart markers
  const markers: ChartMarker[] = (fills ?? []).map((f) => ({
    time: f.time,
    position: f.side === "BUY" ? "belowBar" as const : "aboveBar" as const,
    color: f.side === "BUY" ? "#00c853" : "#ff1744",
    shape: f.side === "BUY" ? "arrowUp" as const : "arrowDown" as const,
    text: f.side === "BUY" ? "B" : "S",
  }));

  return (
    <div data-testid="candlestick-widget">
      <CandlestickChart
        data={chartData}
        markers={markers}
        isLoading={isLoading}
        error={error instanceof Error ? error : null}
        onRetry={() => refetch()}
        heightClass="h-80"
      />
    </div>
  );
}
