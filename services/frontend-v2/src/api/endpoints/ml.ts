import api from "@/api/client";
import type { MLStatus, DriftStatus, InferenceRecord, TrainingStatus, ReportCard, BattlePlan, LearningEntry, ModelInfo } from "@/types/ml";

export const mlApi = {
  getStatus: () => api.get<MLStatus>("/ml/status"),
  getDrift: (strategyId: string) =>
    api.get<DriftStatus>(`/ml/drift/${strategyId}`),
  getInference: (strategyId: string, lastN = 50) =>
    api.get<InferenceRecord[]>(`/ml/inference/${strategyId}`, { params: { last_n: lastN } }),

  // Autonomous pipeline
  getTrainingStatus: () => api.get<TrainingStatus>("/autonomous/training-status"),
  getBattlePlan: () => api.get<BattlePlan>("/autonomous/battle-plan"),
  getReportCard: () => api.get<ReportCard>("/autonomous/report-card"),
  getLearningLog: () => api.get<LearningEntry[]>("/autonomous/learning-log/"),
  getModels: () => api.get<ModelInfo[]>("/autonomous/models/"),
  toggleRealMoney: (enabled: boolean) =>
    api.post("/autonomous/real-money/toggle", { enabled }),
};
