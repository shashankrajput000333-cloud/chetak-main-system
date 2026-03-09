import api from "@/api/client";
import type { WalkForwardRequest, WalkForwardResult } from "@/types/walk-forward";

export const walkForwardApi = {
  run: (data: WalkForwardRequest) =>
    api.post<{ result_uid: string }>("/walk-forward/run", data),
  getResult: (uid: string) =>
    api.get<WalkForwardResult>(`/walk-forward/${uid}`),
  listResults: () =>
    api.get<WalkForwardResult[]>("/walk-forward/"),
};
