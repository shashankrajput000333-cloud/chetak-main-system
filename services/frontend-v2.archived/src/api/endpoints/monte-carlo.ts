import api from "@/api/client";
import type { MonteCarloRequest, MonteCarloResult } from "@/types/monte-carlo";

export const monteCarloApi = {
  run: (data: MonteCarloRequest) =>
    api.post<MonteCarloResult>("/monte-carlo/run", data),
};
