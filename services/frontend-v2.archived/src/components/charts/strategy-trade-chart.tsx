import { useEffect, useRef, useState, useCallback } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  createChart,
  createSeriesMarkers,
  CandlestickSeries,
  type IChartApi,
  type ISeriesApi,
  type CandlestickData,
  type Time,
  type SeriesMarkerBar,
  type ISeriesMarkersPluginApi,
} from "lightweight-charts";
import { marketDataApi } from "@/api/endpoints/market-data";
import { ChartToolbar } from "./chart-toolbar";
import type { Order } from "@/types/trading";

interface StrategyTradeChartProps {
  symbol: string;
  orders: Order[];
  timeframe?: string;
  height?: number;
}

export function StrategyTradeChart({
  symbol,
  orders,
  timeframe: initialTimeframe = "5m",
  height = 400,
}: StrategyTradeChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const markersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const [timeframe, setTimeframe] = useState(initialTimeframe);

  const { data: candles } = useQuery({
    queryKey: ["candles", symbol, timeframe],
    queryFn: () => marketDataApi.getCandles(symbol, timeframe, 500).then((r) => r.data),
    enabled: !!symbol,
    refetchInterval: 60_000,
  });

  // Create chart on mount
  useEffect(() => {
    if (!containerRef.current) return;

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height,
      layout: {
        background: { color: "#0a0a0f" },
        textColor: "#8b8fa3",
      },
      grid: {
        vertLines: { color: "#222233" },
        horzLines: { color: "#222233" },
      },
      crosshair: { mode: 0 },
      timeScale: { borderColor: "#2a2a38" },
      rightPriceScale: { borderColor: "#2a2a38" },
    });

    const series = chart.addSeries(CandlestickSeries, {
      upColor: "#00c853",
      downColor: "#ff1744",
      wickUpColor: "#00c853",
      wickDownColor: "#ff1744",
      borderVisible: false,
    });

    chartRef.current = chart;
    seriesRef.current = series;
    markersRef.current = createSeriesMarkers(series);

    const handleResize = () => {
      if (containerRef.current) {
        chart.applyOptions({ width: containerRef.current.clientWidth });
      }
    };
    window.addEventListener("resize", handleResize);

    return () => {
      window.removeEventListener("resize", handleResize);
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
      markersRef.current = null;
    };
  }, [height]);

  // Update data when candles or orders change
  useEffect(() => {
    const series = seriesRef.current;
    const chart = chartRef.current;
    const markersPlugin = markersRef.current;
    if (!series || !chart || !candles) return;

    const chartData: CandlestickData<Time>[] = candles.map((c) => ({
      time: c.time as Time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }));

    series.setData(chartData);

    // Build markers from filled orders
    if (markersPlugin) {
      const markers: SeriesMarkerBar<Time>[] = orders
        .filter((o) => o.status === "filled" && o.avg_fill_price > 0)
        .map((o) => ({
          time: (Math.floor(new Date(o.created_at).getTime() / 1000)) as Time,
          position: o.side === "BUY" ? "belowBar" as const : "aboveBar" as const,
          color: o.side === "BUY" ? "#00c853" : "#ff1744",
          shape: o.side === "BUY" ? "arrowUp" as const : "arrowDown" as const,
          text: `${o.side} ${o.quantity}`,
        }))
        .sort((a, b) => (a.time as number) - (b.time as number));

      markersPlugin.setMarkers(markers);
    }

    chart.timeScale().fitContent();
  }, [candles, orders]);

  const handleTimeframeChange = useCallback((tf: string) => {
    setTimeframe(tf);
  }, []);

  return (
    <div className="flex flex-col rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-1)] overflow-hidden">
      <ChartToolbar
        symbol={symbol}
        timeframe={timeframe}
        onTimeframeChange={handleTimeframeChange}
      />
      <div ref={containerRef} style={{ height }} />
    </div>
  );
}
