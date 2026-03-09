import api from "@/api/client";
import type { JournalEntry, JournalEntryCreate, JournalEntryUpdate } from "@/types/journal";

export const journalApi = {
  list: (params?: { strategy_id?: string; tag?: string; limit?: number }) =>
    api.get<JournalEntry[]>("/journal/", { params }),
  get: (id: number) => api.get<JournalEntry>(`/journal/${id}`),
  create: (data: JournalEntryCreate) => api.post<JournalEntry>("/journal/", data),
  update: (id: number, data: JournalEntryUpdate) =>
    api.patch<JournalEntry>(`/journal/${id}`, data),
  delete: (id: number) => api.delete(`/journal/${id}`),
};
