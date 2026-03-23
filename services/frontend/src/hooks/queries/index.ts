// Query hooks barrel export
// Each module wraps TanStack Query hooks for a backend API domain.

export { useDashboardSummary } from "./useDashboard";

export {
  useStrategies,
  useStrategy,
  useStrategyMetrics,
  useStrategyVersions,
  useStrategyRegimePerformance,
  useEnableStrategy,
  useDisableStrategy,
} from "./useStrategies";

export {
  useOrders,
  useOrder,
  useOrderDecision,
  useOrderLatency,
  usePositions,
  useLivePnL,
} from "./useTrading";

export {
  useRiskMetrics,
  useVaR,
  useConcentration,
  useCorrelations,
  useRegime,
  useOTR,
  useKillSwitchStatus,
  useActivateKillSwitch,
  useDeactivateKillSwitch,
  useRunStressTest,
} from "./useRisk";

export {
  useAttribution,
  useBrinsonAttribution,
  useMonthlyReturns,
  useByStrategy,
  useDrawdown,
  useRollingMetrics,
  useReturnsHistogram,
  useSentiment,
  useFillQuality,
  useCorrelationRisk,
  useTimeOfDay,
  useTearsheet,
  useQQPlot,
  useYearlyReturns,
  useFactorAttribution,
} from "./useAnalytics";

export {
  useMLStatus,
  useMLDrift,
  useMLInference,
  useAnomalyState,
  useMLCalibration,
  useRegimeState,
  useModelComparison,
  useFeatureImportance,
  useHyperoptResults,
  useTrainingPipeline,
} from "./useMLPipeline";

export {
  useSystemHealth,
  useReadinessStatus,
  useTrainingStatus,
  useBattlePlan,
  useReportCard,
  useLearningLog,
  useAutonomousModels,
  useDataStatus,
  usePipelineStatus,
} from "./useSystem";

export type {
  PipelineTaskRecord,
  PipelineSummary,
  PipelineStatusResponse,
} from "./useSystem";

export {
  useRunBacktest,
  useBacktestResults,
  useBacktestList,
  useRunVectorizedBacktest,
  useRunPortfolioBacktest,
  useRunStressBacktest,
  useRunMLBacktest,
  useRunBatchBacktest,
  useWalkForward,
} from "./useBacktest";

export {
  useJournalEntries,
  useJournalEntry,
  useCreateJournalEntry,
  useDeleteJournalEntry,
} from "./useJournal";

export {
  useBrokers,
  useBroker,
  useBrokerTokenStatus,
  useTestBrokerConnection,
} from "./useBrokers";

export {
  useLeaderboard,
  useAllocation,
  useMLComparison,
  useAutoPilotLog,
  useAutoPilotConfig,
} from "./useIntelligence";

export { useInstruments } from "./useInstruments";

export {
  useReportPnL,
  useTaxSummary,
  useMarginReport,
} from "./useReports";

export type {
  PnLEntry,
  PnLResponse,
  TaxCategory,
  TaxSummaryResponse,
  MarginResponse,
} from "./useReports";
