import { useRef, useEffect } from "react";
import * as d3 from "d3";
import { ChartWrapper } from "@/components/charts/ChartWrapper";
import type { DailyReturn } from "./types";

interface CalendarHeatmapProps {
  data: DailyReturn[];
  isLoading?: boolean;
  error?: Error | null;
  onRetry?: () => void;
}

/**
 * CalendarHeatmap -- GitHub-style calendar grid rendered with D3.
 * Each cell = 1 day, color intensity = daily return.
 * Green (profit), Red (loss), neutral gray (zero/no data).
 */
export function CalendarHeatmap({
  data,
  isLoading,
  error,
  onRetry,
}: CalendarHeatmapProps) {
  const svgRef = useRef<SVGSVGElement>(null);

  useEffect(() => {
    if (!svgRef.current || data.length === 0) return;

    const svg = d3.select(svgRef.current);
    svg.selectAll("*").remove();

    const width = svgRef.current.clientWidth || 600;
    const cellSize = Math.min(14, Math.floor((width - 60) / 53));
    const height = cellSize * 7 + 40;

    // Parse data into a map: "YYYY-MM-DD" -> return_pct
    const returnMap = new Map<string, number>();
    data.forEach((d) => {
      returnMap.set(d.date, d.return_pct);
    });

    // Determine year range
    const dates = data.map((d) => new Date(d.date));
    const minDate = d3.min(dates) ?? new Date();
    const maxDate = d3.max(dates) ?? new Date();
    const startYear = minDate.getFullYear();
    const endYear = maxDate.getFullYear();

    // Color scale: diverging red-gray-green
    const maxAbs = d3.max(data, (d) => Math.abs(d.return_pct)) ?? 1;
    const colorScale = (v: number) => {
      if (v > 0) {
        const t = Math.min(v / maxAbs, 1);
        return d3.interpolateRgb("#1a1a24", "#00c853")(t);
      } else if (v < 0) {
        const t = Math.min(Math.abs(v) / maxAbs, 1);
        return d3.interpolateRgb("#1a1a24", "#ff1744")(t);
      }
      return "#1a1a24";
    };

    const g = svg
      .attr("width", width)
      .attr("height", height * (endYear - startYear + 1) + 8)
      .append("g")
      .attr("transform", "translate(36, 16)");

    const monthNames = [
      "Jan", "Feb", "Mar", "Apr", "May", "Jun",
      "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ];

    const dayNames = ["", "Mon", "", "Wed", "", "Fri", ""];

    for (let year = startYear; year <= endYear; year++) {
      const yearOffset = (year - startYear) * (cellSize * 7 + 24);

      // Year label
      g.append("text")
        .attr("x", -32)
        .attr("y", yearOffset + cellSize * 3.5)
        .attr("text-anchor", "start")
        .attr("fill", "#8888a0")
        .attr("font-size", "10px")
        .attr("font-weight", "600")
        .text(String(year));

      // Day labels (left side)
      dayNames.forEach((name, i) => {
        if (name) {
          g.append("text")
            .attr("x", -4)
            .attr("y", yearOffset + i * cellSize + cellSize * 0.75)
            .attr("text-anchor", "end")
            .attr("fill", "#55556a")
            .attr("font-size", "8px")
            .text(name);
        }
      });

      // Generate all days for this year within the data range
      const yearStart = new Date(year, 0, 1);
      const yearEnd = new Date(year, 11, 31);
      const rangeStart = year === startYear ? minDate : yearStart;
      const rangeEnd = year === endYear ? maxDate : yearEnd;

      const dayRange = d3.timeDays(rangeStart, new Date(rangeEnd.getTime() + 86400000));

      dayRange.forEach((day) => {
        const weekOfYear = d3.timeMonday.count(d3.timeYear(day), day);
        const dayOfWeek = day.getDay();
        // Adjust: D3 Sunday = 0, we want Monday = 0
        const adjustedDay = dayOfWeek === 0 ? 6 : dayOfWeek - 1;

        const dateStr = d3.timeFormat("%Y-%m-%d")(day);
        const returnVal = returnMap.get(dateStr);

        g.append("rect")
          .attr("x", weekOfYear * cellSize)
          .attr("y", yearOffset + adjustedDay * cellSize)
          .attr("width", cellSize - 1.5)
          .attr("height", cellSize - 1.5)
          .attr("rx", 2)
          .attr("fill", returnVal !== undefined ? colorScale(returnVal) : "#111118")
          .attr("stroke", "#0a0a0f")
          .attr("stroke-width", 0.5)
          .append("title")
          .text(
            returnVal !== undefined
              ? `${dateStr}: ${returnVal >= 0 ? "+" : ""}${returnVal.toFixed(2)}%`
              : dateStr,
          );
      });

      // Month labels (top)
      for (let m = 0; m < 12; m++) {
        const monthStart = new Date(year, m, 1);
        if (monthStart < rangeStart || monthStart > rangeEnd) continue;
        const weekOfMonth = d3.timeMonday.count(d3.timeYear(monthStart), monthStart);

        g.append("text")
          .attr("x", weekOfMonth * cellSize)
          .attr("y", yearOffset - 4)
          .attr("fill", "#55556a")
          .attr("font-size", "9px")
          .text(monthNames[m]);
      }
    }
  }, [data]);

  return (
    <ChartWrapper
      isLoading={isLoading}
      error={error}
      isEmpty={data.length === 0}
      onRetry={onRetry}
      heightClass="h-full"
      testId="calendar-heatmap"
    >
      <div className="w-full h-full overflow-auto p-2">
        <svg
          ref={svgRef}
          className="w-full"
          data-testid="calendar-heatmap-svg"
          role="img"
          aria-label="Calendar Heatmap"
        />
      </div>
    </ChartWrapper>
  );
}
