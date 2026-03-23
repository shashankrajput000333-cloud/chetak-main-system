import { useRef, useEffect } from "react";
import * as d3 from "d3";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import type { QQPlotData } from "./types";

interface QQPlotProps {
  data: QQPlotData | null;
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * QQPlot -- D3-rendered scatter plot of observed vs theoretical quantiles.
 * Shows a diagonal reference line (red dashed) and excess kurtosis annotation.
 */
export function QQPlot({ data, isLoading, error, onRetry }: QQPlotProps) {
  const svgRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!svgRef.current || !data || data.theoretical.length === 0) return;

    const svg = d3.select(svgRef.current);
    svg.selectAll("*").remove();

    const width = svgRef.current.clientWidth || 280;
    const height = svgRef.current.clientHeight || 240;
    const margin = { top: 16, right: 16, bottom: 32, left: 40 };
    const innerW = width - margin.left - margin.right;
    const innerH = height - margin.top - margin.bottom;

    const g = svg
      .append("g")
      .attr("transform", `translate(${margin.left},${margin.top})`);

    const allValues = [...data.theoretical, ...data.observed];
    const extent = d3.extent(allValues) as [number, number];
    const pad = (extent[1] - extent[0]) * 0.1;

    const xScale = d3
      .scaleLinear()
      .domain([extent[0] - pad, extent[1] + pad])
      .range([0, innerW]);

    const yScale = d3
      .scaleLinear()
      .domain([extent[0] - pad, extent[1] + pad])
      .range([innerH, 0]);

    // Grid lines
    g.append("g")
      .attr("transform", `translate(0,${innerH})`)
      .call(
        d3.axisBottom(xScale).ticks(5).tickSize(-innerH).tickFormat(() => ""),
      )
      .selectAll("line")
      .attr("stroke", "#222233")
      .attr("stroke-dasharray", "3,3");

    g.append("g")
      .call(d3.axisLeft(yScale).ticks(5).tickSize(-innerW).tickFormat(() => ""))
      .selectAll("line")
      .attr("stroke", "#222233")
      .attr("stroke-dasharray", "3,3");

    // Remove domain lines from grids
    g.selectAll(".domain").remove();

    // Axes
    g.append("g")
      .attr("transform", `translate(0,${innerH})`)
      .call(d3.axisBottom(xScale).ticks(5))
      .attr("color", "#55556a")
      .attr("font-size", "9px");

    g.append("g")
      .call(d3.axisLeft(yScale).ticks(5))
      .attr("color", "#55556a")
      .attr("font-size", "9px");

    // Reference line (diagonal)
    const lineMin = extent[0] - pad;
    const lineMax = extent[1] + pad;
    g.append("line")
      .attr("x1", xScale(lineMin))
      .attr("y1", yScale(lineMin))
      .attr("x2", xScale(lineMax))
      .attr("y2", yScale(lineMax))
      .attr("stroke", "#ff1744")
      .attr("stroke-width", 1.5)
      .attr("stroke-dasharray", "6,4")
      .attr("opacity", 0.7);

    // Scatter points
    const points = data.theoretical.map((t, i) => ({
      theoretical: t,
      observed: data.observed[i],
    }));

    g.selectAll("circle")
      .data(points)
      .enter()
      .append("circle")
      .attr("cx", (d) => xScale(d.theoretical))
      .attr("cy", (d) => yScale(d.observed))
      .attr("r", 3)
      .attr("fill", "#6366f1")
      .attr("opacity", 0.7);

    // Axis labels
    g.append("text")
      .attr("x", innerW / 2)
      .attr("y", innerH + 26)
      .attr("text-anchor", "middle")
      .attr("fill", "#8888a0")
      .attr("font-size", "10px")
      .text("Theoretical Quantiles");

    g.append("text")
      .attr("transform", "rotate(-90)")
      .attr("x", -innerH / 2)
      .attr("y", -30)
      .attr("text-anchor", "middle")
      .attr("fill", "#8888a0")
      .attr("font-size", "10px")
      .text("Observed Quantiles");

    // Kurtosis annotation
    if (data.excess_kurtosis > 1) {
      g.append("text")
        .attr("x", innerW - 4)
        .attr("y", 12)
        .attr("text-anchor", "end")
        .attr("fill", "#f59e0b")
        .attr("font-size", "10px")
        .attr("font-family", "JetBrains Mono, monospace")
        .text(`Kurtosis: ${data.excess_kurtosis.toFixed(2)}`);
    }
  }, [data]);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={!data || data.theoretical.length === 0}
      onRetry={onRetry}
      heightClass="h-full"
      testId="qq-plot"
    >
      <svg
        ref={svgRef}
        className="w-full h-full"
        data-testid="qq-plot-svg"
        role="img"
        aria-label="Q-Q Plot"
      />
    </ChartWrapper>
  );
}
