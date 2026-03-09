import api from "@/api/client";
import type { OrchestratorStatus } from "@/types/api";

export const orchestratorApi = {
  getStatus: () => api.get<OrchestratorStatus>("/orchestrator/status"),
  start: () => api.post("/orchestrator/start"),
  stop: () => api.post("/orchestrator/stop"),
};
