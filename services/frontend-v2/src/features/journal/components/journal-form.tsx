import { useState, useEffect } from "react";
import { useQueryClient, useMutation } from "@tanstack/react-query";
import { toast } from "sonner";
import { TrendingUp, TrendingDown, Minus } from "lucide-react";
import { journalApi } from "@/api/endpoints/journal";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
  DialogFooter,
} from "@/components/ui/dialog";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import type { JournalEntry } from "@/types/journal";

const SENTIMENTS = [
  { value: "bullish", label: "Bullish", icon: TrendingUp, color: "var(--color-profit)" },
  { value: "bearish", label: "Bearish", icon: TrendingDown, color: "var(--color-loss)" },
  { value: "neutral", label: "Neutral", icon: Minus, color: "var(--color-text-muted)" },
] as const;

interface JournalFormProps {
  entry?: JournalEntry;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

export function JournalForm({ entry, open, onOpenChange }: JournalFormProps) {
  const queryClient = useQueryClient();
  const isEditing = !!entry;

  const [title, setTitle] = useState("");
  const [body, setBody] = useState("");
  const [sentiment, setSentiment] = useState<"bullish" | "bearish" | "neutral">("neutral");
  const [tagsText, setTagsText] = useState("");
  const [strategyId, setStrategyId] = useState("");
  const [orderId, setOrderId] = useState("");

  // Reset form when dialog opens or entry changes
  useEffect(() => {
    if (open) {
      if (entry) {
        setTitle(entry.title);
        setBody(entry.body);
        setSentiment(entry.sentiment);
        setTagsText(entry.tags.join(", "));
        setStrategyId(entry.strategy_id ?? "");
        setOrderId(entry.order_id ?? "");
      } else {
        setTitle("");
        setBody("");
        setSentiment("neutral");
        setTagsText("");
        setStrategyId("");
        setOrderId("");
      }
    }
  }, [open, entry]);

  const createMutation = useMutation({
    mutationFn: journalApi.create,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["journal"] });
      toast.success("Entry saved");
      onOpenChange(false);
    },
    onError: () => {
      toast.error("Failed to create entry");
    },
  });

  const updateMutation = useMutation({
    mutationFn: (data: Parameters<typeof journalApi.update>[1]) =>
      journalApi.update(entry!.id, data),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["journal"] });
      toast.success("Entry saved");
      onOpenChange(false);
    },
    onError: () => {
      toast.error("Failed to update entry");
    },
  });

  const isPending = createMutation.isPending || updateMutation.isPending;

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();

    const trimmedTitle = title.trim();
    if (!trimmedTitle) return;

    const tags = tagsText
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);

    if (isEditing) {
      updateMutation.mutate({
        title: trimmedTitle,
        body,
        tags,
        sentiment,
      });
    } else {
      createMutation.mutate({
        title: trimmedTitle,
        body: body || undefined,
        sentiment,
        tags: tags.length > 0 ? tags : undefined,
        strategy_id: strategyId.trim() || null,
        order_id: orderId.trim() || null,
      });
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{isEditing ? "Edit Entry" : "New Journal Entry"}</DialogTitle>
          <DialogDescription>
            {isEditing
              ? "Update your journal entry."
              : "Record your trading thoughts and observations."}
          </DialogDescription>
        </DialogHeader>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor="journal-title">Title</Label>
            <Input
              id="journal-title"
              placeholder="Entry title"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              required
            />
          </div>

          <div className="space-y-2">
            <Label htmlFor="journal-body">Body</Label>
            <textarea
              id="journal-body"
              placeholder="Write your thoughts..."
              value={body}
              onChange={(e) => setBody(e.target.value)}
              rows={4}
              className="flex min-h-[80px] w-full rounded-md border bg-[var(--color-surface-1)] px-3 py-2 text-sm text-[var(--color-text-primary)] border-[var(--color-surface-4)] focus:outline-none focus:ring-1 focus:ring-[var(--color-primary)] resize-y"
            />
          </div>

          <div className="space-y-2">
            <Label>Sentiment</Label>
            <div className="flex gap-2">
              {SENTIMENTS.map(({ value, label, icon: Icon, color }) => (
                <Button
                  key={value}
                  type="button"
                  variant={sentiment === value ? "default" : "outline"}
                  size="sm"
                  className={cn(
                    "flex-1 gap-1",
                    sentiment === value && `bg-[${color}]/20 text-[${color}] border-[${color}]/40 hover:bg-[${color}]/30`,
                  )}
                  style={
                    sentiment === value
                      ? { backgroundColor: `color-mix(in srgb, ${color} 20%, transparent)`, color, borderColor: `color-mix(in srgb, ${color} 40%, transparent)` }
                      : undefined
                  }
                  onClick={() => setSentiment(value)}
                >
                  <Icon size={14} />
                  {label}
                </Button>
              ))}
            </div>
          </div>

          <div className="space-y-2">
            <Label htmlFor="journal-tags">Tags</Label>
            <Input
              id="journal-tags"
              placeholder="momentum, breakout, earnings"
              value={tagsText}
              onChange={(e) => setTagsText(e.target.value)}
            />
            <p className="text-xs text-[var(--color-text-muted)]">
              Separate with commas
            </p>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div className="space-y-2">
              <Label htmlFor="journal-strategy-id">Strategy ID</Label>
              <Input
                id="journal-strategy-id"
                placeholder="Optional"
                value={strategyId}
                onChange={(e) => setStrategyId(e.target.value)}
              />
            </div>
            <div className="space-y-2">
              <Label htmlFor="journal-order-id">Order ID</Label>
              <Input
                id="journal-order-id"
                placeholder="Optional"
                value={orderId}
                onChange={(e) => setOrderId(e.target.value)}
              />
            </div>
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => onOpenChange(false)}
              disabled={isPending}
            >
              Cancel
            </Button>
            <Button type="submit" disabled={isPending || !title.trim()}>
              {isPending
                ? "Saving..."
                : isEditing
                  ? "Save Changes"
                  : "Create Entry"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
