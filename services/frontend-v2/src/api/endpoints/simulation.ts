import api from "@/api/client";
import type {
  BacktestRequest,
  BacktestResult,
  PortfolioBacktestRequest,
  StressTestRequest,
  StressTestResult,
  PaperSession,
  ScannerRequest,
  ScannerResult,
} from "@/types/simulation";

export const simulationApi = {
  // Backtest
  runBacktest: (data: BacktestRequest) =>
    api.post<BacktestResult>("/backtest/run", data),
  runVectorized: (data: BacktestRequest) =>
    api.post<BacktestResult>("/backtest/run-vectorized", data),
  runPortfolio: (data: PortfolioBacktestRequest) =>
    api.post<BacktestResult>("/backtest/portfolio", data),
  runStress: (data: StressTestRequest) =>
    api.post<StressTestResult>("/backtest/stress", data),
  runML: (data: BacktestRequest) =>
    api.post<BacktestResult>("/backtest/ml", data),
  getResult: (id: string) =>
    api.get<BacktestResult>(`/backtest/results/${id}`),
  listResults: () =>
    api.get<BacktestResult[]>("/backtest/list/"),

  // Paper trading
  startPaper: (data: { strategy_type: string; symbols: string[]; initial_capital?: number }) =>
    api.post<PaperSession>("/paper-trading/start", data),
  getPaperStatus: (sessionId: string) =>
    api.get<PaperSession>(`/paper-trading/${sessionId}/status`),
  stopPaper: (sessionId: string) =>
    api.post(`/paper-trading/${sessionId}/stop`),
  listPaperSessions: () =>
    api.get<PaperSession[]>("/paper-trading/sessions/"),

  // Scanner
  runScanner: (data: ScannerRequest) =>
    api.post<ScannerResult[]>("/scanner/run", data),
};
