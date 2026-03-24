import { useState } from "react";
import { Pencil, Trash2, TrendingUp, TrendingDown, Minus } from "lucide-react";
import { useTab } from "@/hooks/use-tab";
import { Card, CardContent } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatTimeAgo, formatISTDate } from "@/lib/formatters";
import { cn } from "@/lib/utils";
import type { JournalEntry } from "@/types/journal";

const SENTIMENT_CONFIG = {
  bullish: {
    label: "Bullish",
    className: "bg-[var(--color-profit)]/15 text-[var(--color-profit)] border-[var(--color-profit)]/30",
    icon: TrendingUp,
  },
  bearish: {
    label: "Bearish",
    className: "bg-[var(--color-loss)]/15 text-[var(--color-loss)] border-[var(--color-loss)]/30",
    icon: TrendingDown,
  },
  neutral: {
    label: "Neutral",
    className: "bg-[var(--color-text-muted)]/15 text-[var(--color-text-muted)] border-[var(--color-text-muted)]/30",
    icon: Minus,
  },
} as const;

interface JournalEntryCardProps {
  entry: JournalEntry;
  onEdit: (entry: JournalEntry) => void;
  onDelete: (id: number) => void;
}

export function JournalEntryCard({ entry, onEdit, onDelete }: JournalEntryCardProps) {
  const [expanded, setExpanded] = useState(false);
  const { openStrategy } = useTab();

  const sentiment = SENTIMENT_CONFIG[entry.sentiment];
  const SentimentIcon = sentiment.icon;

  function handleDelete(e: React.MouseEvent) {
    e.stopPropagation();
    if (window.confirm("Delete this entry?")) {
      onDelete(entry.id);
    }
  }

  function handleEdit(e: React.MouseEvent) {
    e.stopPropagation();
    onEdit(entry);
  }

  return (
    <Card className="hover:border-[var(--color-primary)]/50 transition-colors border-[var(--color-border)] bg-[var(--color-surface-1)]">
      <CardContent className="p-4">
        {/* Header: title + actions */}
        <div className="flex items-start justify-between gap-2 mb-2">
          <h3 className="text-lg font-semibold text-[var(--color-text-primary)] leading-tight">
            {entry.title}
          </h3>
          <div className="flex items-center gap-1 shrink-0">
            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7 text-[var(--color-text-muted)] hover:text-[var(--color-text-primary)]"
              onClick={handleEdit}
            >
              <Pencil size={14} />
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="h-7 w-7 text-[var(--color-text-muted)] hover:text-[var(--color-loss)]"
              onClick={handleDelete}
            >
              <Trash2 size={14} />
            </Button>
          </div>
        </div>

        {/* Body text */}
        {entry.body && (
          <p
            className={cn(
              "text-sm text-[var(--color-text-secondary)] mb-3 cursor-pointer",
              !expanded && "line-clamp-3",
            )}
            onClick={() => setExpanded((prev) => !prev)}
          >
            {entry.body}
          </p>
        )}

        {/* Sentiment + tags row */}
        <div className="flex items-center flex-wrap gap-2 mb-3">
          <Badge className={cn("gap-1", sentiment.className)}>
            <SentimentIcon size={12} />
            {sentiment.label}
          </Badge>
          {entry.tags.map((tag) => (
            <Badge key={tag} variant="outline" className="text-[10px] px-1.5 py-0">
              {tag}
            </Badge>
          ))}
        </div>

        {/* Strategy link */}
        {entry.strategy_id && (
          <p className="text-xs text-[var(--color-text-muted)] mb-2">
            Strategy:{" "}
            <button
              type="button"
              className="text-[var(--color-primary)] hover:underline"
              onClick={(e) => {
                e.stopPropagation();
                openStrategy(entry.strategy_id!);
              }}
            >
              {entry.strategy_id}
            </button>
          </p>
        )}

        {/* Timestamps */}
        <div className="flex items-center justify-between text-xs text-[var(--color-text-muted)] pt-2 border-t border-[var(--color-border)]">
          <span>{formatISTDate(entry.created_at)}</span>
          <span>updated {formatTimeAgo(entry.updated_at)}</span>
        </div>
      </CardContent>
    </Card>
  );
}
