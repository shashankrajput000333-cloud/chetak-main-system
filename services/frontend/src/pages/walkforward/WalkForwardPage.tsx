import { Repeat, MessageSquare } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";

export default function WalkForwardPage() {
  return (
    <div className="space-y-6">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <Repeat className="h-6 w-6" /> Walk-Forward Analysis
      </h1>
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12 text-muted-foreground">
          <MessageSquare className="mb-2 h-8 w-8 opacity-40" />
          <span className="text-sm">Use AI Chat to run walk-forward validation</span>
          <span className="mt-1 text-xs">
            Configure strategy, symbols, date range, and window parameters via the chat assistant.
          </span>
        </CardContent>
      </Card>
    </div>
  );
}
