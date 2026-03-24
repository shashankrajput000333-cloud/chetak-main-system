import { http, HttpResponse } from "msw";
import { mockRiskMetrics, mockKillSwitchStatus, mockVaR, mockConcentration, mockCorrelations } from "../data/risk";

export const riskHandlers = [
  http.get("/api/v1/risk/metrics", () => {
    return HttpResponse.json(mockRiskMetrics);
  }),

  http.get("/api/v1/risk/kill-switch/status", () => {
    return HttpResponse.json(mockKillSwitchStatus);
  }),

  http.post("/api/v1/risk/kill-switch/activate", () => {
    return HttpResponse.json({
      ...mockKillSwitchStatus,
      is_active: true,
      state: "triggered",
      triggered_by: "admin",
      triggered_at_ms: Date.now(),
      reason: "Test activation",
    });
  }),

  http.post("/api/v1/risk/kill-switch/deactivate", () => {
    return HttpResponse.json(mockKillSwitchStatus);
  }),

  http.get("/api/v1/risk/var", () => {
    return HttpResponse.json(mockVaR);
  }),

  http.get("/api/v1/risk/concentration", () => {
    return HttpResponse.json(mockConcentration);
  }),

  http.get("/api/v1/risk/correlations", () => {
    return HttpResponse.json(mockCorrelations);
  }),

  http.post("/api/v1/risk/strategies/:id/halt", () => {
    return HttpResponse.json({ status: "halted" });
  }),

  http.post("/api/v1/risk/strategies/:id/resume", () => {
    return HttpResponse.json({ status: "running" });
  }),
];
