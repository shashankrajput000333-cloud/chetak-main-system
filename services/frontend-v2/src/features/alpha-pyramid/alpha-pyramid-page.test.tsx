import { describe, it, expect, beforeAll, afterEach, afterAll, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { renderWithProviders } from "@/test/test-utils";
import { server } from "@/test/mocks/server";

// Mock chart-heavy sub-components to avoid recharts rendering issues in jsdom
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
});
