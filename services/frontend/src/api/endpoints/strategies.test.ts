/**
 * Tests for strategies API endpoints.
 */
import { describe, it, expect } from "vitest";
import { server } from "@/test/mocks/server";
import { http, HttpResponse } from "msw";

// Note: Using the mock handlers from test setup which provide strategies API

describe("strategiesApi (via MSW handlers)", () => {
  describe("list strategies", () => {
    it("should return list of strategies", async () => {
      // Test through the mock handlers already set up
      const response = await fetch("/api/v1/strategies");
      const data = await response.json();

      expect(Array.isArray(data)).toBe(true);
      expect(data.length).toBeGreaterThan(0);
      expect(data[0]).toHaveProperty("id");
      expect(data[0]).toHaveProperty("name");
    });
  });

  describe("get strategy", () => {
    it("should return strategy by ID", async () => {
      const response = await fetch("/api/v1/strategies/strat-001");
      const data = await response.json();

      expect(response.status).toBe(200);
      expect(data.id).toBe("strat-001");
    });

    it("should return 404 for non-existent strategy", async () => {
      const response = await fetch("/api/v1/strategies/non-existent");

      expect(response.status).toBe(404);
    });
  });

  describe("create strategy", () => {
    it("should create new strategy", async () => {
      const response = await fetch("/api/v1/strategies", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: "New Strategy",
          description: "Test strategy",
          type: "momentum",
          parameters: { period: 10 },
        }),
      });

      expect(response.status).toBe(201);

      const data = await response.json();
      expect(data.name).toBe("New Strategy");
      expect(data.status).toBe("inactive");
    });
  });

  describe("update strategy", () => {
    it("should update strategy", async () => {
      const response = await fetch("/api/v1/strategies/strat-001", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          name: "Updated Strategy",
        }),
      });

      expect(response.status).toBe(200);

      const data = await response.json();
      expect(data.name).toBe("Updated Strategy");
    });
  });

  describe("delete strategy", () => {
    it("should delete strategy", async () => {
      const response = await fetch("/api/v1/strategies/strat-001", {
        method: "DELETE",
      });

      expect(response.status).toBe(204);
    });
  });
});

describe("orchestratorApi (via MSW handlers)", () => {
  describe("get status", () => {
    it("should return orchestrator status", async () => {
      const response = await fetch("/api/v1/orchestrator/status");
      const data = await response.json();

      expect(response.status).toBe(200);
      expect(data).toHaveProperty("sessions");
      expect(data).toHaveProperty("active_sessions");
      expect(data).toHaveProperty("total_strategies");
    });
  });

  describe("deploy strategy", () => {
    it("should deploy strategy with PIN", async () => {
      const response = await fetch("/api/v1/orchestrator/deploy", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Trading-PIN": "1234",
        },
        body: JSON.stringify({
          strategy_id: "strat-001",
        }),
      });

      expect(response.status).toBe(200);

      const data = await response.json();
      expect(data.status).toBe("deployed");
    });

    it("should fail without PIN", async () => {
      const response = await fetch("/api/v1/orchestrator/deploy", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          strategy_id: "strat-001",
        }),
      });

      expect(response.status).toBe(403);
    });
  });

  describe("undeploy strategy", () => {
    it("should undeploy strategy", async () => {
      const response = await fetch(
        "/api/v1/orchestrator/undeploy?strategy_id=strat-001",
        {
          method: "POST",
          headers: {
            "X-Trading-PIN": "1234",
          },
        }
      );

      expect(response.status).toBe(200);

      const data = await response.json();
      expect(data.status).toBe("undeployed");
    });
  });

  describe("pause/resume strategy", () => {
    it("should pause strategy", async () => {
      const response = await fetch(
        "/api/v1/orchestrator/pause?strategy_id=strat-001",
        { method: "POST" }
      );

      expect(response.status).toBe(200);

      const data = await response.json();
      expect(data.status).toBe("paused");
    });

    it("should resume strategy", async () => {
      const response = await fetch(
        "/api/v1/orchestrator/resume?strategy_id=strat-001",
        { method: "POST" }
      );

      expect(response.status).toBe(200);

      const data = await response.json();
      expect(data.status).toBe("resumed");
    });
  });
});
