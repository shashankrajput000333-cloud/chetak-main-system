import { useEffect, useRef } from "react";
import {
  createChart,
  IChartApi,
  ISeriesApi,
  HistogramData,
  ColorType,
} from "lightweight-charts";
import { useMarketStore } from "@/stores/marketStore";

interface VolumeChartProps {
  symbol: string;
  height?: number;
}

export default function VolumeChart({ symbol, height = 150 }: VolumeChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  const resizeObserverRef = useRef<ResizeObserver | null>(null);

  // Initialize chart
  useEffect(() => {
    if (!containerRef.current) return;

    // Create chart with dark theme
    const chart = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#0f172a" },
        textColor: "#e2e8f0",
      },
      grid: {
        vertLines: { color: "#1e293b" },
        horzLines: { color: "#1e293b" },
      },
      width: containerRef.current.clientWidth,
      height: height,
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        borderColor: "#1e293b",
      },
      rightPriceScale: {
        borderColor: "#1e293b",
      },
      crosshair: {
        vertLine: {
          color: "#64748b",
          width: 1,
          style: 3, // Dashed
          labelBackgroundColor: "#475569",
        },
        horzLine: {
          color: "#64748b",
          width: 1,
          style: 3,
          labelBackgroundColor: "#475569",
        },
      },
    });

    chartRef.current = chart;

    // Add histogram series for volume
    const histogramSeries = chart.addHistogramSeries({
      priceFormat: {
        type: "volume",
      },
      priceScaleId: "", // Use default price scale
    });

    seriesRef.current = histogramSeries;

    // Setup resize observer for responsive sizing
    resizeObserverRef.current = new ResizeObserver((entries) => {
      if (entries.length === 0 || !chartRef.current) return;
      const { width } = entries[0].contentRect;
      chartRef.current.applyOptions({ width });
    });

    resizeObserverRef.current.observe(containerRef.current);

    // Subscribe to market store for live updates (imperative pattern)
    const unsubscribe = useMarketStore.subscribe((state) => {
      if (!seriesRef.current) return;

      const symbolCandles = state.candles.get(symbol);
      if (!symbolCandles || symbolCandles.length === 0) return;

      // Convert candles to volume histogram data
      const volumeData = symbolCandles.map((candle) => {
        // Determine color based on price movement (up/down)
        const isUp = candle.close >= candle.open;
        const color = isUp ? "#10b981" : "#ef4444"; // Profit green / Loss red

        return {
          time: candle.time as HistogramData["time"],
          value: candle.volume || 0,
          color: color,
        };
      });

      seriesRef.current.setData(volumeData);
    });

    // Load initial data from store
    const initialCandles = useMarketStore.getState().getCandles(symbol);
    if (initialCandles.length > 0) {
      const volumeData = initialCandles.map((candle) => {
        const isUp = candle.close >= candle.open;
        const color = isUp ? "#10b981" : "#ef4444";

        return {
          time: candle.time as HistogramData["time"],
          value: candle.volume || 0,
          color: color,
        };
      });

      histogramSeries.setData(volumeData);
    }

    // Cleanup
    return () => {
      unsubscribe();
      if (resizeObserverRef.current && containerRef.current) {
        resizeObserverRef.current.unobserve(containerRef.current);
        resizeObserverRef.current.disconnect();
      }
      if (chartRef.current) {
        chartRef.current.remove();
      }
      chartRef.current = null;
      seriesRef.current = null;
      resizeObserverRef.current = null;
    };
  }, [symbol, height]); // Re-initialize if symbol or height changes

  return (
    <div
      ref={containerRef}
      className="rounded-lg bg-slate-800"
      style={{ height: `${height}px` }}
    />
  );
}
