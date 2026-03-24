import { useState, useMemo } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, Search, BookOpen } from "lucide-react";
import { toast } from "sonner";
import { journalApi } from "@/api/endpoints/journal";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { EmptyState } from "@/components/feedback/empty-state";
import { JournalEntryCard } from "./components/journal-entry-card";
import { JournalForm } from "./components/journal-form";
import type { JournalEntry } from "@/types/journal";

export default function JournalPage() {
  const queryClient = useQueryClient();
  const [formOpen, setFormOpen] = useState(false);
  const [editingEntry, setEditingEntry] = useState<JournalEntry | undefined>();
  const [search, setSearch] = useState("");

  const { data: entries, isLoading } = useQuery({
    queryKey: ["journal"],
    queryFn: () => journalApi.list().then((r) => r.data),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => journalApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["journal"] });
      toast.success("Entry deleted");
    },
    onError: () => {
      toast.error("Failed to delete entry");
    },
  });

  const filtered = useMemo(() => {
    if (!entries) return [];
    const sorted = [...entries].sort(
      (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
    );
    if (!search.trim()) return sorted;
    const query = search.toLowerCase();
    return sorted.filter(
      (e) =>
        e.title.toLowerCase().includes(query) ||
        e.body.toLowerCase().includes(query),
    );
  }, [entries, search]);

  function handleEdit(entry: JournalEntry) {
    setEditingEntry(entry);
    setFormOpen(true);
  }

  function handleFormOpenChange(open: boolean) {
    setFormOpen(open);
    if (!open) {
      setEditingEntry(undefined);
    }
  }

  return (
    <div className="p-4 space-y-4">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
            Trade Journal
          </h1>
          <Badge variant="secondary" className="text-xs">
            {filtered.length}
          </Badge>
        </div>
        <Button size="sm" onClick={() => setFormOpen(true)}>
          <Plus size={16} />
          New Entry
        </Button>
      </div>

      {/* Search */}
      <div className="relative">
        <Search
          size={14}
          className="absolute left-3 top-1/2 -translate-y-1/2 text-[var(--color-text-muted)]"
        />
        <Input
          placeholder="Search by title or body..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="pl-8 h-8 text-sm"
        />
      </div>

      {/* Entry list */}
      {isLoading ? (
        <div className="space-y-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Skeleton key={i} className="h-[140px] rounded-xl" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <EmptyState
          icon={<BookOpen size={32} />}
          title={search ? "No matching entries" : "No journal entries yet"}
          description={
            search
              ? "Try adjusting your search terms."
              : "Start recording your trading thoughts and analysis."
          }
          action={
            !search ? (
              <Button size="sm" onClick={() => setFormOpen(true)}>
                <Plus size={16} />
                New Entry
              </Button>
            ) : undefined
          }
        />
      ) : (
        <div className="space-y-3">
          {filtered.map((entry) => (
            <JournalEntryCard
              key={entry.id}
              entry={entry}
              onEdit={handleEdit}
              onDelete={(id) => deleteMutation.mutate(id)}
            />
          ))}
        </div>
      )}

      {/* Form dialog */}
      <JournalForm
        entry={editingEntry}
        open={formOpen}
        onOpenChange={handleFormOpenChange}
      />
    </div>
  );
}
