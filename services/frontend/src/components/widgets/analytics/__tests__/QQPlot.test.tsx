import { describe, it, expect, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QQPlot } from "../QQPlot";

// Mock d3 fully to avoid SVG rendering in jsdom
vi.mock("d3", () => {
  // Create a chainable mock that returns itself for any method call
  const createChainable = (): unknown => {
    const handler: ProxyHandler<object> = {
      get: (_target, prop) => {
        if (prop === Symbol.toPrimitive) return () => 0;
        if (prop === "domain" || prop === "range") {
          return vi.fn().mockReturnValue(new Proxy(vi.fn((v: number) => v), handler));
        }
        return vi.fn().mockReturnValue(new Proxy({}, handler));
      },
      apply: () => new Proxy({}, handler),
    };
    return new Proxy(vi.fn(), handler);
  };

  return {
    select: vi.fn(() => createChainable()),
    scaleLinear: vi.fn(() => {
      const fn = Object.assign(vi.fn((v: number) => v), {
        domain: vi.fn().mockReturnThis(),
        range: vi.fn().mockReturnThis(),
      });
      fn.domain = vi.fn().mockReturnValue(fn);
      fn.range = vi.fn().mockReturnValue(fn);
      return fn;
    }),
    extent: vi.fn(() => [-3, 3]),
    axisBottom: vi.fn(() => createChainable()),
    axisLeft: vi.fn(() => createChainable()),
  };
});

describe("QQPlot", () => {
  it("renders loading state", () => {
    render(<QQPlot data={null} isLoading />);
    expect(screen.getByTestId("qq-plot-loading")).toBeInTheDocument();
  });

  it("renders error state", () => {
    render(<QQPlot data={null} error={new Error("fail")} />);
    expect(screen.getByTestId("qq-plot-error")).toBeInTheDocument();
  });

  it("renders empty state when data is null", () => {
    render(<QQPlot data={null} />);
    expect(screen.getByTestId("qq-plot-empty")).toBeInTheDocument();
  });

  it("renders empty state when theoretical is empty", () => {
    render(
      <QQPlot data={{ theoretical: [], observed: [], excess_kurtosis: 0 }} />,
    );
    expect(screen.getByTestId("qq-plot-empty")).toBeInTheDocument();
  });

  it("renders SVG element with data", () => {
    render(
      <QQPlot
        data={{
          theoretical: [-2, -1, 0, 1, 2],
          observed: [-2.3, -0.9, 0.1, 1.1, 2.5],
          excess_kurtosis: 1.5,
        }}
      />,
    );
    expect(screen.getByTestId("qq-plot")).toBeInTheDocument();
    expect(screen.getByTestId("qq-plot-svg")).toBeInTheDocument();
  });
});
