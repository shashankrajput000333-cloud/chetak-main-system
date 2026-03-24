import api from "@/api/client";
import type { BrokerInfo, BrokerDetail, TokenStatus, BrokerCredentials, BrokerTestResult } from "@/types/broker";

export const brokersApi = {
  list: () => api.get<BrokerInfo[]>("/brokers/"),
  get: (name: string) => api.get<BrokerDetail>(`/brokers/${name}`),
  getTokenStatus: (name: string) => api.get<TokenStatus>(`/brokers/${name}/token-status`),
  updateCredentials: (name: string, data: BrokerCredentials) =>
    api.put(`/brokers/${name}/credentials`, data),
  test: (name: string) => api.post<BrokerTestResult>(`/brokers/${name}/test`),
  getAuthUrl: (name: string) => api.get<{ url: string }>(`/brokers/${name}/auth-url`),
  exchangeToken: (name: string, code: string) =>
    api.post(`/brokers/${name}/exchange-token`, { code }),
};
