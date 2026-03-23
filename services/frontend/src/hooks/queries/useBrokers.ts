import { useQuery, useMutation } from "@tanstack/react-query";
import api from "@/api/client";

/** List all broker connections */
export function useBrokers() {
  return useQuery({
    queryKey: ["brokers"],
    queryFn: () => api.get("/brokers").then((r) => r.data),
    refetchInterval: 30_000,
  });
}

/** Get broker details */
export function useBroker(brokerName: string) {
  return useQuery({
    queryKey: ["brokers", brokerName],
    queryFn: () =>
      api.get(`/brokers/${brokerName}`).then((r) => r.data),
    enabled: !!brokerName,
  });
}

/** Get broker token status */
export function useBrokerTokenStatus(brokerName: string) {
  return useQuery({
    queryKey: ["brokers", brokerName, "token-status"],
    queryFn: () =>
      api.get(`/brokers/${brokerName}/token-status`).then((r) => r.data),
    enabled: !!brokerName,
    refetchInterval: 60_000,
  });
}

/** Test broker connection */
export function useTestBrokerConnection() {
  return useMutation({
    mutationFn: (brokerName: string) =>
      api.post(`/brokers/${brokerName}/test`).then((r) => r.data),
  });
}
