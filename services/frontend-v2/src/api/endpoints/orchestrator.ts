import api from "@/api/client";
import type { OrchestratorStatus, DeployRequest, DeployResponse } from "@/types/api";

export const orchestratorApi = {
  getStatus: () => api.get<OrchestratorStatus>("/orchestrator/status"),
  deploy: (data: DeployRequest) => api.post<DeployResponse>("/orchestrator/deploy", data),
  undeploy: (strategyId: string) =>
    api.post<{ status: string; strategy_id: string }>("/orchestrator/undeploy", null, {
      params: { strategy_id: strategyId },
    }),
  pause: (strategyId: string) =>
    api.post<{ status: string; strategy_id: string }>("/orchestrator/pause", null, {
      params: { strategy_id: strategyId },
    }),
  resume: (strategyId: string) =>
    api.post<{ status: string; strategy_id: string }>("/orchestrator/resume", null, {
      params: { strategy_id: strategyId },
    }),
};
