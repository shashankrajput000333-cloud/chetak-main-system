import { http, HttpResponse } from "msw";
import { mockAttribution, mockMonthlyPnL, mockByStrategy } from "../data/analytics";

export const analyticsHandlers = [
  http.get("/api/v1/analytics/attribution", () => {
    return HttpResponse.json(mockAttribution);
  }),

  http.get("/api/v1/analytics/monthly", () => {
    return HttpResponse.json(mockMonthlyPnL);
  }),

  http.get("/api/v1/analytics/by-strategy", () => {
    return HttpResponse.json(mockByStrategy);
  }),

  http.get("/api/v1/analytics/performance", () => {
    return HttpResponse.json({
      dates: ["2026-03-01", "2026-03-02", "2026-03-03"],
      equity_curve: [1000, 1120, 1245.5],
      daily_returns: [0, 0.12, 0.112],
      drawdown: [0, 0, -0.5],
    });
  }),
];
