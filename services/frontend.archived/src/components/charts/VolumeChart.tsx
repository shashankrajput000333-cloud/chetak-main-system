import { useEffect, useRef } from "react";
import {
  createChart,
  HistogramSeries,
  type IChartApi,
  type ISeriesApi,
  type HistogramData,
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

  useEffect(() => {
    if (!containerRef.current) return;

    const chart = createChart(containerRef.current, {
      layout: {
        background: { color: "#0a0a0f" },
        textColor: "#a0a0b0",
      },
      grid: {
        vertLines: { color: "#2a2a38" },
        horzLines: { color: "#2a2a38" },
      },
      width: containerRef.current.clientWidth,
      height,
      timeScale: {
        timeVisible: true,
        secondsVisible: false,
        borderColor: "#2a2a38",
      },
      rightPriceScale: { borderColor: "#2a2a38" },
      crosshair: {
        vertLine: { color: "#606070", width: 1, style: 3, labelBackgroundColor: "#1a1a24" },
        horzLine: { color: "#606070", width: 1, style: 3, labelBackgroundColor: "#1a1a24" },
      },
    });

    chartRef.current = chart;

    const histogramSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "",
    });

    seriesRef.current = histogramSeries;

    resizeObserverRef.current = new ResizeObserver((entries) => {
      if (entries.length === 0 || !chartRef.current) return;
      chartRef.current.applyOptions({ width: entries[0].contentRect.width });
    });
    resizeObserverRef.current.observe(containerRef.current);

    const toVolumeData = (candles: ReturnType<typeof useMarketStore.getState>["candles"] extends Map<string, infer V> ? V : never) =>
      (candles as { time: unknown; open: number; close: number; volume?: number }[]).map((c) => ({
        time: c.time as HistogramData["time"],
        value: c.volume ?? 0,
        color: c.close >= c.open ? "#00c85340" : "#ff174440",
      }));

    const unsubscribe = useMarketStore.subscribe((state) => {
      if (!seriesRef.current) return;
      const symbolCandles = state.candles.get(symbol);
      if (!symbolCandles || symbolCandles.length === 0) return;
      seriesRef.current.setData(toVolumeData(symbolCandles));
    });

    const initialCandles = useMarketStore.getState().getCandles(symbol);
    if (initialCandles.length > 0) {
      histogramSeries.setData(toVolumeData(initialCandles));
    }

    return () => {
      unsubscribe();
      resizeObserverRef.current?.disconnect();
      chartRef.current?.remove();
      chartRef.current = null;
      seriesRef.current = null;
      resizeObserverRef.current = null;
    };
  }, [symbol, height]);

  return (
    <div
      ref={containerRef}
      className="rounded-lg bg-card"
      style={{ height: `${height}px` }}
    />
  );
}
