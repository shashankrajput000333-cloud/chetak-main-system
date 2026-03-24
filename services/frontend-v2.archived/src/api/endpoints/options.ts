import api from "@/api/client";
import type { GreeksRequest, GreeksResult, PayoffRequest, PayoffResult } from "@/types/options";

export const optionsApi = {
  computeGreeks: (data: GreeksRequest) =>
    api.post<GreeksResult>("/options/greeks", data),
  computePayoff: (data: PayoffRequest) =>
    api.post<PayoffResult>("/options/payoff", data),
  buildStrategy: (data: { legs: PayoffRequest["legs"]; spot_price: number }) =>
    api.post("/options/strategy-builder", data),
};
