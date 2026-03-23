import { useQuery } from "@tanstack/react-query";
import api from "@/api/client";

/** List instruments (Nifty 200 universe) */
export function useInstruments(params?: { exchange?: string }) {
  return useQuery({
    queryKey: ["instruments", params],
    queryFn: () =>
      api.get("/instruments", { params }).then((r) => r.data),
    staleTime: 300_000, // 5 min — instrument list rarely changes
  });
}
