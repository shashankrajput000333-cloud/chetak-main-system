import { useEffect, useRef } from "react";
import {
  createChart,
  IChartApi,
  ISeriesApi,
  LineData,
  ColorType,
} from "lightweight-charts";

interface EquityCurveProps {
  data: { time: string; value: number }[];
  height?: number;
}

export default function EquityCurve({ data, height = 300 }: EquityCurveProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Area"> | null>(null);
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

    // Add area series with gradient fill
    const areaSeries = chart.addAreaSeries({
      lineColor: "#10b981", // Profit green
      topColor: "rgba(16, 185, 129, 0.4)", // Profit green with transparency
      bottomColor: "rgba(16, 185, 129, 0)", // Transparent
      lineWidth: 2,
      priceFormat: {
        type: "price",
        precision: 2,
        minMove: 0.01,
      },
    });

    seriesRef.current = areaSeries;

    // Setup resize observer for responsive sizing
    resizeObserverRef.current = new ResizeObserver((entries) => {
      if (entries.length === 0 || !chartRef.current) return;
      const { width } = entries[0].contentRect;
      chartRef.current.applyOptions({ width });
    });

    resizeObserverRef.current.observe(containerRef.current);

    // Cleanup
    return () => {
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
  }, [height]);

  // Update data when it changes
  useEffect(() => {
    if (!seriesRef.current || data.length === 0) return;

    // Convert data to LineData format
    const formattedData: LineData[] = data.map((point) => ({
      time: point.time as any, // Lightweight charts accepts string dates
      value: point.value,
    }));

    seriesRef.current.setData(formattedData);

    // Fit content to visible range
    if (chartRef.current) {
      chartRef.current.timeScale().fitContent();
    }
  }, [data]);

  return (
    <div
      ref={containerRef}
      className="rounded-lg bg-slate-800"
      style={{ height: `${height}px` }}
    />
  );
}
