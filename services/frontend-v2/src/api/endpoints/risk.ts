import api from "@/api/client";
import type {
  KillSwitchStatus,
  RiskMetrics,
  VaRResponse,
  ConcentrationResponse,
  CorrelationResponse,
} from "@/types/risk";

export const riskApi = {
  getKillSwitch: () => api.get<KillSwitchStatus>("/risk/kill-switch/status"),
  activateKillSwitch: (reason: string, pin: string) =>
    api.post<KillSwitchStatus>("/risk/kill-switch/activate", { reason, pin }),
  resetKillSwitch: (pin: string) =>
    api.post<KillSwitchStatus>("/risk/kill-switch/deactivate", { pin }),
  getRiskMetrics: () => api.get<RiskMetrics>("/risk/metrics"),
  getVaR: (lookbackDays = 252) =>
    api.get<VaRResponse>("/risk/var", { params: { lookback_days: lookbackDays } }),
  getConcentration: () => api.get<ConcentrationResponse>("/risk/concentration"),
  getCorrelations: () => api.get<CorrelationResponse>("/risk/correlations"),
  haltStrategy: (id: string, reason: string, pin: string) =>
    api.post(`/risk/strategies/${id}/halt`, { reason, pin }),
  resumeStrategy: (id: string, pin: string) =>
    api.post(`/risk/strategies/${id}/resume`, { pin }),
};
