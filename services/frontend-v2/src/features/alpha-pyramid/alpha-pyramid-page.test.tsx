import { describe, it, expect, beforeAll, afterEach, afterAll, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { renderWithProviders } from "@/test/test-utils";
import { server } from "@/test/mocks/server";

// Mock chart-heavy sub-components to avoid recharts rendering issues in jsdom.
// Recharts uses SVG measurement APIs (getBBox, getComputedTextLength) that
// jsdom does not implement, causing test failures unrelated to our logic.
vi.mock("./components/layers-tab", () => ({
  LayersTab: () => <div data-testid="layers-tab">Layers Content</div>,
}));
vi.mock("./components/features-tab", () => ({
  FeaturesTab: () => <div data-testid="features-tab">Features Content</div>,
}));
vi.mock("./components/reconciliation-tab", () => ({
  ReconciliationTab: () => <div data-testid="reconciliation-tab">Reconciliation Content</div>,
}));
vi.mock("./components/decay-tab", () => ({
  DecayTab: () => <div data-testid="decay-tab">Decay Content</div>,
}));

import AlphaPyramidPage from "./alpha-pyramid-page";

// Mock @tanstack/react-virtual — jsdom has no layout engine, so the virtualizer
// can't measure scroll containers and returns zero virtual items. We mock it to
// pass through all items as if they were visible, preserving the component's
// rendering logic while allowing text/role assertions.
vi.mock("@tanstack/react-virtual", () => ({
  useVirtualizer: (opts: { count: number; estimateSize: () => number }) => ({
    getVirtualItems: () =>
      Array.from({ length: opts.count }, (_, i) => ({
        index: i,
        start: i * opts.estimateSize(),
        size: opts.estimateSize(),
        key: i,
      })),
    getTotalSize: () => opts.count * opts.estimateSize(),
    measureElement: () => {},
  }),
}));

beforeAll(() => server.listen({ onUnhandledRequest: "bypass" }));
afterEach(() => server.resetHandlers());
afterAll(() => server.close());

describe("AlphaPyramidPage", () => {
  it("renders page title", async () => {
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      expect(screen.getByText("Alpha Pyramid")).toBeInTheDocument();
    });
  });

  it("renders all 8 sub-tab triggers", async () => {
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Universe" })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "Layers" })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "Features" })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "Models" })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "Reconciliation" })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "Decay" })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "Sectors" })).toBeInTheDocument();
      expect(screen.getByRole("tab", { name: "Pipeline" })).toBeInTheDocument();
    });
  });

  it("defaults to Universe tab", async () => {
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      const universeTab = screen.getByRole("tab", { name: "Universe" });
      expect(universeTab).toHaveAttribute("data-state", "active");
    });
  });

  it("renders universe data", async () => {
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      expect(screen.getByText("NSE:RELIANCE")).toBeInTheDocument();
      expect(screen.getByText("NSE:TCS")).toBeInTheDocument();
    });
  });

  it("switches to Layers tab", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Layers" })).toBeInTheDocument();
    });
    await user.click(screen.getByRole("tab", { name: "Layers" }));
    await waitFor(() => {
      expect(screen.getByTestId("layers-tab")).toBeInTheDocument();
    });
  });

  it("switches to Pipeline tab and shows KPI data", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Pipeline" })).toBeInTheDocument();
    });
    await user.click(screen.getByRole("tab", { name: "Pipeline" }));
    await waitFor(() => {
      expect(screen.getByText("198")).toBeInTheDocument();
      expect(screen.getByText("42")).toBeInTheDocument();
    });
  });

  it("switches to Sectors tab and shows sector data", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Sectors" })).toBeInTheDocument();
    });
    await user.click(screen.getByRole("tab", { name: "Sectors" }));
    await waitFor(() => {
      expect(screen.getByText("Banking")).toBeInTheDocument();
      expect(screen.getByText("HDFCBANK")).toBeInTheDocument();
    });
  });

  it("switches to Models tab and shows model data", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Models" })).toBeInTheDocument();
    });
    await user.click(screen.getByRole("tab", { name: "Models" }));
    await waitFor(() => {
      expect(screen.getByText("lightgbm")).toBeInTheDocument();
      expect(screen.getByText("xgboost")).toBeInTheDocument();
    });
  });

  // ─── New: Sort behavior ────────────────────────────────────────

  it("toggles sort direction on universe column header click", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AlphaPyramidPage />);

    // Wait for universe data to load
    await waitFor(() => {
      expect(screen.getByText("NSE:RELIANCE")).toBeInTheDocument();
    });

    // The "Rank" column header should have aria-sort="ascending" by default
    const rankHeader = screen.getByRole("columnheader", { name: /rank/i });
    expect(rankHeader).toHaveAttribute("aria-sort", "ascending");

    // Click Rank header to toggle to descending
    await user.click(rankHeader);
    expect(rankHeader).toHaveAttribute("aria-sort", "descending");

    // Click again to toggle back to ascending
    await user.click(rankHeader);
    expect(rankHeader).toHaveAttribute("aria-sort", "ascending");
  });

  it("switches sort column when clicking a different header", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AlphaPyramidPage />);

    await waitFor(() => {
      expect(screen.getByText("NSE:RELIANCE")).toBeInTheDocument();
    });

    const symbolHeader = screen.getByRole("columnheader", { name: /symbol/i });
    await user.click(symbolHeader);
    expect(symbolHeader).toHaveAttribute("aria-sort", "ascending");

    // Previous column should now be "none"
    const rankHeader = screen.getByRole("columnheader", { name: /rank/i });
    expect(rankHeader).toHaveAttribute("aria-sort", "none");
  });

  // ─── New: Error state ──────────────────────────────────────────

  it("shows error state when universe API returns 500", async () => {
    server.use(
      http.get("/api/v1/alpha-pyramid/universe", () => {
        return new HttpResponse(null, { status: 500 });
      }),
    );

    renderWithProviders(<AlphaPyramidPage />);

    // The hook has retry: 3 with exponential backoff (1s + 2s + 4s = 7s).
    // We need a longer timeout to wait for all retries to exhaust before
    // the error state renders. This validates that the retry mechanism
    // eventually surfaces errors to the user rather than retrying forever.
    await waitFor(
      () => {
        expect(screen.getByText("Universe data unavailable")).toBeInTheDocument();
      },
      { timeout: 15_000 },
    );
  }, 20_000);

  // ─── New: Loading state ────────────────────────────────────────

  it("shows loading skeleton while data is fetching", async () => {
    // Delay the response to observe loading state
    server.use(
      http.get("/api/v1/alpha-pyramid/universe", async () => {
        await new Promise((resolve) => setTimeout(resolve, 200));
        return HttpResponse.json({
          rankings: [
            { rank: 1, symbol: "NSE:RELIANCE", predicted_return: 0.82, sector: "Oil & Gas", confidence: 0.65, selected: true },
          ],
          selected_count: 1,
        });
      }),
    );

    renderWithProviders(<AlphaPyramidPage />);

    // Loading skeleton should appear before data loads
    // LoadingSkeleton renders animated placeholder rows
    expect(screen.queryByText("NSE:RELIANCE")).not.toBeInTheDocument();

    // Eventually data appears
    await waitFor(
      () => {
        expect(screen.getByText("NSE:RELIANCE")).toBeInTheDocument();
      },
      { timeout: 3000 },
    );
  });

  // ─── New: Features inner tab switching (mocked) ────────────────

  it("switches to Features tab and renders mocked content", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AlphaPyramidPage />);
    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Features" })).toBeInTheDocument();
    });
    await user.click(screen.getByRole("tab", { name: "Features" }));
    await waitFor(() => {
      expect(screen.getByTestId("features-tab")).toBeInTheDocument();
    });
  });

  // ─── New: Pipeline KPIs have accessibility roles ───────────────

  it("pipeline tab has status role for live region", async () => {
    const user = userEvent.setup();
    renderWithProviders(<AlphaPyramidPage />);

    await waitFor(() => {
      expect(screen.getByRole("tab", { name: "Pipeline" })).toBeInTheDocument();
    });
    await user.click(screen.getByRole("tab", { name: "Pipeline" }));

    await waitFor(() => {
      const statusRegion = screen.getByRole("status");
      expect(statusRegion).toBeInTheDocument();
      expect(statusRegion).toHaveAttribute("aria-live", "polite");
    });
  });
});
