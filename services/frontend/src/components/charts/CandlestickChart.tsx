import { useEffect, useRef } from "react";
import {
  createChart,
  IChartApi,
  ISeriesApi,
  CandlestickData,
  ColorType,
} from "lightweight-charts";
import { useMarketStore, type CandleData } from "@/stores/marketStore";

interface CandlestickChartProps {
  symbol: string;
  initialData?: CandleData[];
  height?: number;
}

export default function CandlestickChart({
  symbol,
  initialData = [],
  height = 400,
}: CandlestickChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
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

    // Add candlestick series
    const candlestickSeries = chart.addCandlestickSeries({
      upColor: "#10b981",
      downColor: "#ef4444",
      borderUpColor: "#10b981",
      borderDownColor: "#ef4444",
      wickUpColor: "#10b981",
      wickDownColor: "#ef4444",
    });

    seriesRef.current = candlestickSeries;

    // Set initial data if provided
    if (initialData.length > 0) {
      const formattedData = initialData.map((candle) => ({
        time: candle.time as CandlestickData["time"],
        open: candle.open,
        high: candle.high,
        low: candle.low,
        close: candle.close,
      }));
      candlestickSeries.setData(formattedData);
    }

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

      // Update with latest candle data
      const formattedData = symbolCandles.map((candle) => ({
        time: candle.time as CandlestickData["time"],
        open: candle.open,
        high: candle.high,
        low: candle.low,
        close: candle.close,
      }));

      seriesRef.current.setData(formattedData);
    });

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

  // Set initial data from store if not provided
  useEffect(() => {
    if (initialData.length === 0 && seriesRef.current) {
      const candles = useMarketStore.getState().getCandles(symbol);
      if (candles.length > 0) {
        const formattedData = candles.map((candle) => ({
          time: candle.time as CandlestickData["time"],
          open: candle.open,
          high: candle.high,
          low: candle.low,
          close: candle.close,
        }));
        seriesRef.current.setData(formattedData);
      }
    }
  }, [symbol, initialData]);

  return (
    <div
      ref={containerRef}
      className="rounded-lg bg-slate-800"
      style={{ height: `${height}px` }}
    />
  );
}
