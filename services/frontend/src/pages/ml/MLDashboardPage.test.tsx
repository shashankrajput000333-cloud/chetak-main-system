/**
 * Tests for MlDashboardPage.
 */
import { describe, it, expect, vi } from "vitest";
import { render, screen, waitFor, fireEvent } from "@/test/utils/render";
import MlDashboardPage from "./MLDashboardPage";
import { setMockStrategies } from "@/test/mocks/handlers";

describe("MlDashboardPage", () => {
  beforeEach(() => {
    setMockStrategies([
      {
        id: "strat-001",
        name: "EMA Crossover",
        description: "EMA crossover",
        type: "momentum",
        status: "active",
        parameters: {},
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
      },
    ]);
  });

  describe("rendering", () => {
    it("should render the ML Dashboard heading", () => {
      render(<MlDashboardPage />);
      expect(screen.getByText("ML Dashboard")).toBeInTheDocument();
    });

    it("should render strategy selector", () => {
      render(<MlDashboardPage />);
      expect(screen.getByText("Strategy:")).toBeInTheDocument();
    });
  });

  describe("pipeline status cards", () => {
    it("should display Anomaly Detector card", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Anomaly Detector")).toBeInTheDocument();
      });
    });

    it("should display Drift Monitor card", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Drift Monitor")).toBeInTheDocument();
      });
    });

    it("should display Model Server card", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Model Server")).toBeInTheDocument();
      });
    });

    it("should show anomaly detector as Active", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        // Active badge for anomaly detector
        const badges = screen.getAllByText("Active");
        expect(badges.length).toBeGreaterThanOrEqual(1);
      });
    });

    it("should show warmup progress", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("200/200")).toBeInTheDocument();
      });
    });

    it("should display threshold value", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText(/4\.5/)).toBeInTheDocument();
      });
    });

    it("should display champion model info", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Champion")).toBeInTheDocument();
        expect(screen.getByText("xgb")).toBeInTheDocument();
        expect(screen.getByText("v2.1")).toBeInTheDocument();
      });
    });

    it("should display challenger model info", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Challenger")).toBeInTheDocument();
        expect(screen.getByText("lgbm")).toBeInTheDocument();
      });
    });
  });

  describe("feature drift panel", () => {
    it("should render Feature Drift heading", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Feature Drift (PSI)")).toBeInTheDocument();
      });
    });

    it("should show empty drift message when no strategy selected", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText(/no drift data available/i)).toBeInTheDocument();
      });
    });
  });

  describe("penalty gauge", () => {
    it("should render Penalty Gauge heading", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Penalty Gauge")).toBeInTheDocument();
      });
    });

    it("should display combined penalty value", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Combined Penalty")).toBeInTheDocument();
      });
    });
  });

  describe("confidence waterfall", () => {
    it("should render Confidence Waterfall heading", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Confidence Waterfall")).toBeInTheDocument();
      });
    });
  });

  describe("inference table", () => {
    it("should render Recent Inferences heading", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText("Recent Inferences")).toBeInTheDocument();
      });
    });

    it("should show empty inference message when no strategy selected", async () => {
      render(<MlDashboardPage />);
      await waitFor(() => {
        expect(screen.getByText(/no inferences recorded/i)).toBeInTheDocument();
      });
    });
  });
});
