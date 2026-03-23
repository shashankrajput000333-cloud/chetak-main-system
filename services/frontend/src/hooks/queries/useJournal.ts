import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import api from "@/api/client";

interface JournalEntry {
  trade_date: string;
  strategy_id: string;
  notes: string;
  tags?: string[];
  [key: string]: unknown;
}

/** List journal entries */
export function useJournalEntries() {
  return useQuery({
    queryKey: ["journal"],
    queryFn: () => api.get("/journal").then((r) => r.data),
  });
}

/** Get a single journal entry */
export function useJournalEntry(entryId: string) {
  return useQuery({
    queryKey: ["journal", entryId],
    queryFn: () => api.get(`/journal/${entryId}`).then((r) => r.data),
    enabled: !!entryId,
  });
}

/** Create journal entry */
export function useCreateJournalEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (entry: JournalEntry) =>
      api.post("/journal", entry).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["journal"] });
    },
  });
}

/** Delete journal entry */
export function useDeleteJournalEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (entryId: string) =>
      api.delete(`/journal/${entryId}`).then((r) => r.data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["journal"] });
    },
  });
}
