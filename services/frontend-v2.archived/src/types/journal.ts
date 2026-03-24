export interface JournalEntry {
  id: number;
  user_id: number;
  order_id: string | null;
  strategy_id: string | null;
  title: string;
  body: string;
  tags: string[];
  sentiment: "bullish" | "bearish" | "neutral";
  created_at: string;
  updated_at: string;
}

export interface JournalEntryCreate {
  title: string;
  body?: string;
  order_id?: string | null;
  strategy_id?: string | null;
  tags?: string[];
  sentiment?: "bullish" | "bearish" | "neutral";
}

export interface JournalEntryUpdate {
  title?: string;
  body?: string;
  tags?: string[];
  sentiment?: "bullish" | "bearish" | "neutral";
}
