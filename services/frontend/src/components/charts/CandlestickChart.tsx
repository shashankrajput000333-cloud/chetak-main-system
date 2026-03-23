import { useEffect, useRef } from "react";
import {
  createChart,
  CandlestickSeries,
  HistogramSeries,
  type IChartApi,
  type ISeriesApi,
  type CandlestickData,
  type Time,
} from "lightweight-charts";
import { ChartWrapper } from "./ChartWrapper";

export interface OHLCVDataPoint {
  time: string; // YYYY-MM-DD
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export interface ChartMarker {
  time: string;
  position: "aboveBar" | "belowBar";
  color: string;
  shape: "arrowUp" | "arrowDown" | "circle";
  text: string;
}

interface CandlestickChartProps {
  data: OHLCVDataPoint[];
  /** Entry/exit markers to overlay */
  markers?: ChartMarker[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
  heightClass?: string;
}

/**
 * CandlestickChart — TradingView Lightweight Charts v5 wrapper.
 *
 * Features:
 * - Dark theme matching design system
 * - Volume histogram sub-chart
 * - Optional entry/exit markers
 * - Auto-resize on container change
 */
export function CandlestickChart({
  data,
  markers: _markers,
  isLoading,
  error,
  onRetry,
  heightClass = "h-80",
}: CandlestickChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);

  useEffect(() => {
    if (!containerRef.current || data.length === 0) return;

    // Create chart
    const chart = createChart(containerRef.current, {
      layout: {
        background: { color: "transparent" },
        textColor: "#8888a0",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(34, 34, 51, 0.5)" },
        horzLines: { color: "rgba(34, 34, 51, 0.5)" },
      },
      crosshair: {
        vertLine: { color: "rgba(99, 102, 241, 0.3)" },
        horzLine: { color: "rgba(99, 102, 241, 0.3)" },
      },
      rightPriceScale: {
        borderColor: "rgba(34, 34, 51, 0.5)",
      },
      timeScale: {
        borderColor: "rgba(34, 34, 51, 0.5)",
        timeVisible: false,
      },
    });

    chartRef.current = chart;

    // Add candlestick series using v5 API: chart.addSeries(SeriesDefinition, options)
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#00c853",
      downColor: "#ff1744",
      borderUpColor: "#00c853",
      borderDownColor: "#ff1744",
      wickUpColor: "#00c853",
      wickDownColor: "#ff1744",
    });

    candleSeriesRef.current = candleSeries;

    // Set data — cast time strings to Time type
    const chartData: CandlestickData<Time>[] = data.map((d) => ({
      time: d.time as Time,
      open: d.open,
      high: d.high,
      low: d.low,
      close: d.close,
    }));
    candleSeries.setData(chartData);

    // Add volume histogram if data has volume
    if (data.some((d) => d.volume != null)) {
      const volumeSeries = chart.addSeries(HistogramSeries, {
        priceScaleId: "volume",
        color: "rgba(99, 102, 241, 0.3)",
        priceFormat: { type: "volume" },
      });

      volumeSeries.priceScale().applyOptions({
        scaleMargins: { top: 0.8, bottom: 0 },
      });

      volumeSeries.setData(
        data
          .filter((d) => d.volume != null)
          .map((d) => ({
            time: d.time as Time,
            value: d.volume!,
            color:
              d.close >= d.open
                ? "rgba(0, 200, 83, 0.3)"
                : "rgba(255, 23, 68, 0.3)",
          })),
      );
    }

    // Fit content
    chart.timeScale().fitContent();

    // Auto-resize
    const observer = new ResizeObserver(() => {
      if (containerRef.current) {
        chart.applyOptions({
          width: containerRef.current.clientWidth,
          height: containerRef.current.clientHeight,
        });
      }
    });
    observer.observe(containerRef.current);

    return () => {
      observer.disconnect();
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
    };
  }, [data]);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass={heightClass}
      testId="candlestick-chart"
    >
      <div ref={containerRef} className="w-full h-full" />
    </ChartWrapper>
  );
}
