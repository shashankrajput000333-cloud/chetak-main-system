import { http, HttpResponse } from "msw";
import { mockStrategies, mockStrategyMetrics } from "../data/strategies";

export const strategiesHandlers = [
  http.get("/api/v1/strategies", () => {
    return HttpResponse.json(mockStrategies);
  }),

  http.get("/api/v1/strategies/:id", ({ params }) => {
    const strategy = mockStrategies.find((s) => s.id === params.id);
    if (!strategy) {
      return HttpResponse.json({ detail: "Not found" }, { status: 404 });
    }
    return HttpResponse.json(strategy);
  }),

  http.post("/api/v1/strategies", async ({ request }) => {
    const body = (await request.json()) as Record<string, unknown>;
    return HttpResponse.json({
      ...mockStrategies[0],
      id: "strat-new",
      strategy_id: body.strategy_type,
      name: body.name,
      strategy_type: body.strategy_type,
      type: body.strategy_type,
    });
  }),

  http.patch("/api/v1/strategies/:id", () => {
    return HttpResponse.json(mockStrategies[0]);
  }),

  http.post("/api/v1/strategies/:id/enable", () => {
    return HttpResponse.json({ ...mockStrategies[0], is_active: true, enabled: true });
  }),

  http.post("/api/v1/strategies/:id/disable", () => {
    return HttpResponse.json({ ...mockStrategies[0], is_active: false, enabled: false });
  }),

  http.get("/api/v1/strategies/:id/metrics", () => {
    return HttpResponse.json(mockStrategyMetrics);
  }),

  http.get("/api/v1/strategies/:id/versions", () => {
    return HttpResponse.json([
      {
        version: 1,
        parameters: { fast_ema: 9, slow_ema: 21 },
        change_reason: "Initial configuration",
        created_at: "2026-01-15T10:00:00Z",
      },
    ]);
  }),

  http.delete("/api/v1/strategies/:id", () => {
    return new HttpResponse(null, { status: 204 });
  }),
];
