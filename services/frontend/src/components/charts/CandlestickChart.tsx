import { useEffect, useRef } from "react";
import {
  createChart,
  CandlestickSeries,
  type IChartApi,
  type ISeriesApi,
  type CandlestickData,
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

    const candlestickSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#00c853",
      downColor: "#ff1744",
      borderUpColor: "#00c853",
      borderDownColor: "#ff1744",
      wickUpColor: "#00c853",
      wickDownColor: "#ff1744",
    });

    seriesRef.current = candlestickSeries;

    if (initialData.length > 0) {
      candlestickSeries.setData(
        initialData.map((c) => ({
          time: c.time as CandlestickData["time"],
          open: c.open,
          high: c.high,
          low: c.low,
          close: c.close,
        })),
      );
    }

    resizeObserverRef.current = new ResizeObserver((entries) => {
      if (entries.length === 0 || !chartRef.current) return;
      chartRef.current.applyOptions({ width: entries[0].contentRect.width });
    });
    resizeObserverRef.current.observe(containerRef.current);

    const unsubscribe = useMarketStore.subscribe((state) => {
      if (!seriesRef.current) return;
      const symbolCandles = state.candles.get(symbol);
      if (!symbolCandles || symbolCandles.length === 0) return;
      seriesRef.current.setData(
        symbolCandles.map((c) => ({
          time: c.time as CandlestickData["time"],
          open: c.open,
          high: c.high,
          low: c.low,
          close: c.close,
        })),
      );
    });

    return () => {
      unsubscribe();
      resizeObserverRef.current?.disconnect();
      chartRef.current?.remove();
      chartRef.current = null;
      seriesRef.current = null;
      resizeObserverRef.current = null;
    };
  }, [symbol, height, initialData]);

  useEffect(() => {
    if (initialData.length === 0 && seriesRef.current) {
      const candles = useMarketStore.getState().getCandles(symbol);
      if (candles.length > 0) {
        seriesRef.current.setData(
          candles.map((c) => ({
            time: c.time as CandlestickData["time"],
            open: c.open,
            high: c.high,
            low: c.low,
            close: c.close,
          })),
        );
      }
    }
  }, [symbol, initialData]);

  return (
    <div
      ref={containerRef}
      className="rounded-lg bg-card"
      style={{ height: `${height}px` }}
    />
  );
}
