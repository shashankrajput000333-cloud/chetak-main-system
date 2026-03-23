import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { CalendarHeatmap } from "../CalendarHeatmap";

// Mock d3 fully to avoid SVG rendering in jsdom
vi.mock("d3", () => {
  const createChainable = (): unknown => {
    const handler: ProxyHandler<object> = {
      get: (_target, prop) => {
        if (prop === Symbol.toPrimitive) return () => 0;
        if (prop === "domain" || prop === "range") {
          return vi.fn().mockReturnValue(new Proxy(vi.fn((v: number) => v), handler));
        }
        if (prop === "count") return vi.fn(() => 0);
        return vi.fn().mockReturnValue(new Proxy({}, handler));
      },
      apply: () => new Proxy({}, handler),
    };
    return new Proxy(vi.fn(), handler);
  };

  return {
    select: vi.fn(() => createChainable()),
    scaleLinear: vi.fn(() => createChainable()),
    extent: vi.fn(() => [-3, 3]),
    min: vi.fn(() => new Date("2026-01-01")),
    max: vi.fn(() => new Date("2026-03-01")),
    timeDays: vi.fn(() => []),
    timeFormat: vi.fn(() => vi.fn(() => "2026-01-01")),
    timeMonday: { count: vi.fn(() => 0) },
    timeYear: vi.fn(() => new Date("2026-01-01")),
    interpolateRgb: vi.fn(() => vi.fn(() => "#1a1a24")),
  };
});

const sampleData = [
  { date: "2026-01-05", return_pct: 1.2 },
  { date: "2026-01-06", return_pct: -0.5 },
  { date: "2026-01-07", return_pct: 0.8 },
  { date: "2026-02-02", return_pct: -2.1 },
  { date: "2026-02-03", return_pct: 3.4 },
];

describe("CalendarHeatmap", () => {
  it("renders loading state", () => {
    render(<CalendarHeatmap data={[]} isLoading />);
    expect(screen.getByTestId("calendar-heatmap-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<CalendarHeatmap data={[]} error={new Error("fail")} />);
    expect(screen.getByTestId("calendar-heatmap-error")).toBeInTheDocument();
  });

  it("renders empty state", () => {
    render(<CalendarHeatmap data={[]} />);
    expect(screen.getByTestId("calendar-heatmap-empty")).toBeInTheDocument();
  });

  it("renders SVG container with data", () => {
    render(<CalendarHeatmap data={sampleData} />);
    expect(screen.getByTestId("calendar-heatmap")).toBeInTheDocument();
    expect(screen.getByTestId("calendar-heatmap-svg")).toBeInTheDocument();
  });
});
