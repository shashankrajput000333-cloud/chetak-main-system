/**
 * MSW handlers for strategies API endpoints.
 */
import { http, HttpResponse, delay } from "msw";

const API_BASE = "/api/v1";

// Mock strategy data
let mockStrategies: Array<{
  id: string;
  name: string;
  description: string;
  type: string;
  status: "active" | "inactive" | "deployed";
  parameters: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}> = [
  {
    id: "strat-001",
    name: "EMA Crossover",
    description: "Simple EMA crossover strategy",
    type: "momentum",
    status: "active",
    parameters: { fast_period: 9, slow_period: 21 },
    created_at: "2024-01-01T00:00:00Z",
    updated_at: "2024-01-01T00:00:00Z",
  },
  {
    id: "strat-002",
    name: "Mean Reversion",
    description: "Bollinger band mean reversion",
    type: "mean_reversion",
    status: "inactive",
    parameters: { lookback: 20, std_dev: 2 },
    created_at: "2024-01-02T00:00:00Z",
    updated_at: "2024-01-02T00:00:00Z",
  },
];

let strategyIdCounter = 3;

export const strategiesHandlers = [
  // GET /strategies
  http.get(`${API_BASE}/strategies`, async () => {
    await delay(50);
    return HttpResponse.json(mockStrategies);
  }),

  // POST /strategies
  http.post(`${API_BASE}/strategies`, async ({ request }) => {
    await delay(50);
    const body = (await request.json()) as {
      name: string;
      description?: string;
      type: string;
      parameters?: Record<string, unknown>;
    };

    const strategy = {
      id: `strat-${String(strategyIdCounter++).padStart(3, "0")}`,
      name: body.name,
      description: body.description || "",
      type: body.type,
      status: "inactive" as const,
      parameters: body.parameters || {},
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
    };

    mockStrategies.push(strategy);
    return HttpResponse.json(strategy, { status: 201 });
  }),

  // GET /strategies/:id
  http.get(`${API_BASE}/strategies/:id`, async ({ params }) => {
    await delay(50);
    const strategy = mockStrategies.find((s) => s.id === params.id);

    if (!strategy) {
      return HttpResponse.json(
        { detail: "Strategy not found" },
        { status: 404 }
      );
    }

    return HttpResponse.json(strategy);
  }),

  // PATCH /strategies/:id
  http.patch(`${API_BASE}/strategies/:id`, async ({ request, params }) => {
    await delay(50);
    const strategyIndex = mockStrategies.findIndex((s) => s.id === params.id);

    if (strategyIndex === -1) {
      return HttpResponse.json(
        { detail: "Strategy not found" },
        { status: 404 }
      );
    }

    const body = (await request.json()) as Partial<{
      name: string;
      description: string;
      parameters: Record<string, unknown>;
    }>;

    mockStrategies[strategyIndex] = {
      ...mockStrategies[strategyIndex],
      ...body,
      updated_at: new Date().toISOString(),
    };

    return HttpResponse.json(mockStrategies[strategyIndex]);
  }),

  // DELETE /strategies/:id
  http.delete(`${API_BASE}/strategies/:id`, async ({ params }) => {
    await delay(50);
    const strategyIndex = mockStrategies.findIndex((s) => s.id === params.id);

    if (strategyIndex === -1) {
      return HttpResponse.json(
        { detail: "Strategy not found" },
        { status: 404 }
      );
    }

    mockStrategies.splice(strategyIndex, 1);
    return new HttpResponse(null, { status: 204 });
  }),
];

// Orchestrator handlers
export const orchestratorHandlers = [
  // GET /orchestrator/status
  http.get(`${API_BASE}/orchestrator/status`, async () => {
    await delay(50);
    const deployedStrategies = mockStrategies.filter(
      (s) => s.status === "deployed"
    );

    return HttpResponse.json({
      sessions: deployedStrategies.map((s) => ({
        session_id: `session-${s.id}`,
        strategy_id: s.id,
        status: "running",
        started_at: new Date().toISOString(),
      })),
      subscriptions: [],
      conflicts: [],
      active_sessions: deployedStrategies.length,
      total_strategies: mockStrategies.length,
    });
  }),

  // POST /orchestrator/deploy
  http.post(`${API_BASE}/orchestrator/deploy`, async ({ request }) => {
    await delay(50);
    const pin = request.headers.get("X-Trading-PIN");
    if (!pin) {
      return HttpResponse.json(
        { detail: "Trading PIN required" },
        { status: 403 }
      );
    }

    const body = (await request.json()) as {
      strategy_id: string;
      params?: Record<string, unknown>;
    };

    const strategyIndex = mockStrategies.findIndex(
      (s) => s.id === body.strategy_id
    );

    if (strategyIndex === -1) {
      return HttpResponse.json(
        { detail: "Strategy not found" },
        { status: 404 }
      );
    }

    mockStrategies[strategyIndex].status = "deployed";

    return HttpResponse.json({
      session_id: `session-${body.strategy_id}`,
      status: "deployed",
      message: "Strategy deployed successfully",
    });
  }),

  // POST /orchestrator/undeploy
  http.post(`${API_BASE}/orchestrator/undeploy`, async ({ request }) => {
    await delay(50);
    const pin = request.headers.get("X-Trading-PIN");
    if (!pin) {
      return HttpResponse.json(
        { detail: "Trading PIN required" },
        { status: 403 }
      );
    }

    const url = new URL(request.url);
    const strategyId = url.searchParams.get("strategy_id");

    if (!strategyId) {
      return HttpResponse.json(
        { detail: "strategy_id required" },
        { status: 400 }
      );
    }

    const strategyIndex = mockStrategies.findIndex((s) => s.id === strategyId);

    if (strategyIndex === -1) {
      return HttpResponse.json(
        { detail: "Strategy not found" },
        { status: 404 }
      );
    }

    mockStrategies[strategyIndex].status = "inactive";

    return HttpResponse.json({
      status: "undeployed",
      strategy_id: strategyId,
    });
  }),

  // POST /orchestrator/pause
  http.post(`${API_BASE}/orchestrator/pause`, async ({ request }) => {
    await delay(50);
    const url = new URL(request.url);
    const strategyId = url.searchParams.get("strategy_id");

    return HttpResponse.json({
      status: "paused",
      strategy_id: strategyId,
    });
  }),

  // POST /orchestrator/resume
  http.post(`${API_BASE}/orchestrator/resume`, async ({ request }) => {
    await delay(50);
    const url = new URL(request.url);
    const strategyId = url.searchParams.get("strategy_id");

    return HttpResponse.json({
      status: "resumed",
      strategy_id: strategyId,
    });
  }),
];

// Test helpers
export const setMockStrategies = (
  strategies: typeof mockStrategies
): void => {
  mockStrategies = strategies;
};

export const resetStrategiesMocks = (): void => {
  mockStrategies = [
    {
      id: "strat-001",
      name: "EMA Crossover",
      description: "Simple EMA crossover strategy",
      type: "momentum",
      status: "active",
      parameters: { fast_period: 9, slow_period: 21 },
      created_at: "2024-01-01T00:00:00Z",
      updated_at: "2024-01-01T00:00:00Z",
    },
    {
      id: "strat-002",
      name: "Mean Reversion",
      description: "Bollinger band mean reversion",
      type: "mean_reversion",
      status: "inactive",
      parameters: { lookback: 20, std_dev: 2 },
      created_at: "2024-01-02T00:00:00Z",
      updated_at: "2024-01-02T00:00:00Z",
    },
  ];
  strategyIdCounter = 3;
};
