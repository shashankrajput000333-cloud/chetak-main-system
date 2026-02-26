/**
 * Tests for AuditPage.
 *
 * Note on URL: AuditPage uses api from @/api/client (baseURL=/api/v1) but
 * hardcodes the path as "/api/v1/audit-log", so the effective URL becomes
 * /api/v1/api/v1/audit-log. MSW handlers match this full path.
 */
import { describe, it, expect } from "vitest";
import { render, screen, waitFor } from "@/test/utils/render";
import { http, HttpResponse } from "msw";
import { server } from "@/test/mocks/server";
import AuditPage from "./AuditPage";

// AuditPage calls api.get("/api/v1/audit-log") where api has baseURL=/api/v1.
// Axios treats absolute paths as root-relative, concatenating to /api/v1/api/v1/audit-log.
const AUDIT_LOG_URL = "/api/v1/api/v1/audit-log";

describe("AuditPage", () => {
  describe("rendering", () => {
    it("should render the page heading", () => {
      render(<AuditPage />);
      expect(screen.getByText("Audit Log")).toBeInTheDocument();
    });

    it("should render the search input", () => {
      render(<AuditPage />);
      expect(
        screen.getByPlaceholderText("Search by user, action, resource..."),
      ).toBeInTheDocument();
    });

    it("should render the action filter select", () => {
      render(<AuditPage />);
      expect(screen.getByText("All Actions")).toBeInTheDocument();
    });
  });

  describe("table headers", () => {
    it("should render all table column headers", async () => {
      render(<AuditPage />);
      await waitFor(() => {
        expect(screen.getByText("Timestamp")).toBeInTheDocument();
        expect(screen.getByText("Action")).toBeInTheDocument();
        expect(screen.getByText("User")).toBeInTheDocument();
        expect(screen.getByText("IP")).toBeInTheDocument();
        expect(screen.getByText("Resource")).toBeInTheDocument();
      });
    });
  });

  describe("empty state", () => {
    it("should show empty state when no audit entries are returned", async () => {
      server.use(
        http.get(AUDIT_LOG_URL, () => {
          return HttpResponse.json({ entries: [] });
        }),
      );

      render(<AuditPage />);
      await waitFor(() => {
        expect(
          screen.getByText("No audit entries found."),
        ).toBeInTheDocument();
      });
    });
  });

  describe("populated state", () => {
    it("should render audit entries returned by the API", async () => {
      server.use(
        http.get(AUDIT_LOG_URL, () => {
          return HttpResponse.json({
            entries: [
              {
                id: 1,
                action: "LOGIN",
                username: "admin",
                ip_address: "127.0.0.1",
                resource_type: "auth",
                resource_id: "",
                result: "success",
                created_at: "2024-01-01T10:00:00Z",
              },
              {
                id: 2,
                action: "ORDER_PLACED",
                username: "trader1",
                ip_address: "10.0.0.1",
                resource_type: "order",
                resource_id: "ORD-001",
                result: "success",
                created_at: "2024-01-01T10:05:00Z",
              },
            ],
          });
        }),
      );

      render(<AuditPage />);
      await waitFor(() => {
        expect(screen.getByText("admin")).toBeInTheDocument();
        expect(screen.getByText("LOGIN")).toBeInTheDocument();
        expect(screen.getByText("127.0.0.1")).toBeInTheDocument();
      });
    });

    it("should render the action as a badge", async () => {
      server.use(
        http.get(AUDIT_LOG_URL, () => {
          return HttpResponse.json({
            entries: [
              {
                id: 1,
                action: "KILL_SWITCH",
                username: "admin",
                ip_address: "192.168.1.1",
                resource_type: "system",
                resource_id: "",
                result: "success",
                created_at: "2024-01-01T09:00:00Z",
              },
            ],
          });
        }),
      );

      render(<AuditPage />);
      await waitFor(() => {
        expect(screen.getByText("KILL_SWITCH")).toBeInTheDocument();
      });
    });

    it("should render resource_type and resource_id combined", async () => {
      server.use(
        http.get(AUDIT_LOG_URL, () => {
          return HttpResponse.json({
            entries: [
              {
                id: 3,
                action: "STRATEGY_CREATED",
                username: "trader2",
                ip_address: "10.0.0.2",
                resource_type: "strategy",
                resource_id: "strat-001",
                result: "success",
                created_at: "2024-01-01T11:00:00Z",
              },
            ],
          });
        }),
      );

      render(<AuditPage />);
      await waitFor(() => {
        expect(screen.getByText("strategy:strat-001")).toBeInTheDocument();
      });
    });
  });
});
