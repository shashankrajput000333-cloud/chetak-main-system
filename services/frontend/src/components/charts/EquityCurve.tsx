import { useEffect, useRef } from "react";
import {
  createChart,
  AreaSeries,
  type IChartApi,
  type ISeriesApi,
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

    const areaSeries = chart.addSeries(AreaSeries, {
      lineColor: "#00c853",
      topColor: "rgba(0, 200, 83, 0.3)",
      bottomColor: "rgba(0, 200, 83, 0)",
      lineWidth: 2,
      priceFormat: { type: "price", precision: 2, minMove: 0.01 },
    });

    seriesRef.current = areaSeries;

    resizeObserverRef.current = new ResizeObserver((entries) => {
      if (entries.length === 0 || !chartRef.current) return;
      chartRef.current.applyOptions({ width: entries[0].contentRect.width });
    });
    resizeObserverRef.current.observe(containerRef.current);

    return () => {
      resizeObserverRef.current?.disconnect();
      chartRef.current?.remove();
      chartRef.current = null;
      seriesRef.current = null;
      resizeObserverRef.current = null;
    };
  }, [height]);

  useEffect(() => {
    if (!seriesRef.current || data.length === 0) return;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    seriesRef.current.setData(data.map((p) => ({ time: p.time as any, value: p.value })));
    chartRef.current?.timeScale().fitContent();
  }, [data]);

  return (
    <div
      ref={containerRef}
      className="rounded-lg bg-card"
      style={{ height: `${height}px` }}
    />
  );
}
