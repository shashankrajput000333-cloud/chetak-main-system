/**
 * Tests for OrchestratorPage.
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import OrchestratorPage from "./OrchestratorPage";

describe("OrchestratorPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<OrchestratorPage />);
      expect(screen.getByText("Orchestrator Status")).toBeInTheDocument();
    });

    it("should render the Live Sessions card", () => {
      render(<OrchestratorPage />);
      expect(screen.getByText("Live Sessions")).toBeInTheDocument();
    });

    it("should render the Subscriptions card", () => {
      render(<OrchestratorPage />);
      expect(screen.getByText("Subscriptions")).toBeInTheDocument();
    });

    it("should render the Conflict Log card", () => {
      render(<OrchestratorPage />);
      expect(screen.getByText("Conflict Log")).toBeInTheDocument();
    });
  });

  describe("sessions table headers", () => {
    it("should render all session table column headers", async () => {
      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(screen.getByText("Strategy")).toBeInTheDocument();
        expect(screen.getByText("Session")).toBeInTheDocument();
        expect(screen.getByText("State")).toBeInTheDocument();
        expect(screen.getByText("Symbols")).toBeInTheDocument();
        expect(screen.getByText("Broker")).toBeInTheDocument();
        expect(screen.getByText("Uptime")).toBeInTheDocument();
        expect(screen.getByText("Actions")).toBeInTheDocument();
      });
    });
  });

  describe("conflict log table headers", () => {
    it("should render all conflict table column headers", async () => {
      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(screen.getByText("Symbol")).toBeInTheDocument();
        expect(screen.getByText("Strategies")).toBeInTheDocument();
        expect(screen.getByText("Resolution")).toBeInTheDocument();
        expect(screen.getByText("Time")).toBeInTheDocument();
      });
    });
  });

  describe("empty states", () => {
    it("should show empty message when there are no active sessions", async () => {
      server.use(
        http.get("/api/v1/orchestrator/status", () => {
          return HttpResponse.json({
            sessions: [],
            subscriptions: [],
            conflicts: [],
          });
        }),
      );

      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(screen.getByText("No active sessions")).toBeInTheDocument();
      });
    });

    it("should show empty message when there are no subscriptions", async () => {
      server.use(
        http.get("/api/v1/orchestrator/status", () => {
          return HttpResponse.json({
            sessions: [],
            subscriptions: [],
            conflicts: [],
          });
        }),
      );

      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(
          screen.getByText("No active subscriptions"),
        ).toBeInTheDocument();
      });
    });

    it("should show empty message when there are no conflicts", async () => {
      server.use(
        http.get("/api/v1/orchestrator/status", () => {
          return HttpResponse.json({
            sessions: [],
            subscriptions: [],
            conflicts: [],
          });
        }),
      );

      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(screen.getByText("No conflicts recorded")).toBeInTheDocument();
      });
    });
  });

  describe("populated state", () => {
    it("should render session data when sessions are returned", async () => {
      server.use(
        http.get("/api/v1/orchestrator/status", () => {
          return HttpResponse.json({
            sessions: [
              {
                strategy_id: "strat-001",
                session_id: "abcdef12-1234-1234-1234-123456789012",
                state: "active",
                symbols: ["NIFTY", "BANKNIFTY"],
                broker: "fyers",
                uptime_seconds: 3600,
              },
            ],
            subscriptions: [],
            conflicts: [],
          });
        }),
      );

      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(screen.getByText("strat-001")).toBeInTheDocument();
        expect(screen.getByText("active")).toBeInTheDocument();
        expect(screen.getByText("NIFTY, BANKNIFTY")).toBeInTheDocument();
        expect(screen.getByText("fyers")).toBeInTheDocument();
        // 3600s = 1h 0m
        expect(screen.getByText("1h 0m")).toBeInTheDocument();
      });
    });

    it("should render subscription data when subscriptions are returned", async () => {
      server.use(
        http.get("/api/v1/orchestrator/status", () => {
          return HttpResponse.json({
            sessions: [],
            subscriptions: [
              { symbol: "RELIANCE", strategies: ["strat-001", "strat-002"] },
            ],
            conflicts: [],
          });
        }),
      );

      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(screen.getByText("RELIANCE")).toBeInTheDocument();
      });
    });

    it("should render conflict data when conflicts are returned", async () => {
      server.use(
        http.get("/api/v1/orchestrator/status", () => {
          return HttpResponse.json({
            sessions: [],
            subscriptions: [],
            conflicts: [
              {
                symbol: "TCS",
                strategies: ["strat-001", "strat-002"],
                resolution: "first_wins",
                resolved_at: "2024-01-01T10:00:00Z",
              },
            ],
          });
        }),
      );

      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(screen.getByText("TCS")).toBeInTheDocument();
        expect(screen.getByText("first_wins")).toBeInTheDocument();
      });
    });

    it("should display session count in header", async () => {
      server.use(
        http.get("/api/v1/orchestrator/status", () => {
          return HttpResponse.json({
            sessions: [
              {
                strategy_id: "strat-001",
                session_id: "abc-001",
                state: "active",
                symbols: ["NIFTY"],
                broker: "fyers",
                uptime_seconds: 120,
              },
            ],
            subscriptions: [],
            conflicts: [],
          });
        }),
      );

      render(<OrchestratorPage />);
      await waitFor(() => {
        expect(screen.getByText("1 active")).toBeInTheDocument();
      });
    });
  });
});
