import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronUp } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { intelligenceApi } from "@/lib/api";

interface LogEntry {
  timestamp: string;
  action: string;
  strategy_type: string;
  symbol: string;
  allocation: number;
  blended_sharpe: number;
  reason: string;
}

export default function AutoPilotLog() {
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [page, setPage] = useState(1);

  const { data: entries = [] } = useQuery({
    queryKey: ["intelligence", "autopilot-log", page],
    queryFn: async () => {
      const res = await intelligenceApi.getAutopilotLog(page);
      return (res.data ?? []) as LogEntry[];
    },
    refetchInterval: 60_000,
  });

  const toggle = (idx: number) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(idx)) next.delete(idx);
      else next.add(idx);
      return next;
    });
  };

  const actionColor = (action: string) =>
    action === "Promoted" ? "text-emerald-500" : "text-red-500";

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium">
          Auto-Pilot Decision Log
        </CardTitle>
        <div className="flex gap-1">
          <Button
            variant="outline"
            size="sm"
            disabled={page <= 1}
            onClick={() => setPage(page - 1)}
          >
            Prev
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => setPage(page + 1)}
          >
            Next
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        {entries.length === 0 ? (
          <div className="flex h-32 items-center justify-center text-sm text-muted-foreground">
            No decisions yet — auto-pilot runs daily at 17:30 IST
          </div>
        ) : (
          <div className="space-y-1">
            {entries.map((e, i) => (
              <div key={i} className="rounded-md border px-3 py-2">
                <button
                  className="flex w-full items-center justify-between text-left text-sm"
                  onClick={() => toggle(i)}
                >
                  <span>
                    <span className="text-muted-foreground">
                      [
                      {new Date(e.timestamp).toLocaleDateString("en-IN")}]
                    </span>{" "}
                    <span
                      className={cn("font-medium", actionColor(e.action))}
                    >
                      {e.action}
                    </span>{" "}
                    {e.strategy_type} on {e.symbol.replace("NSE:", "")}
                    {e.allocation > 0 && (
                      <span className="text-muted-foreground">
                        {" "}
                        (₹{e.allocation.toLocaleString("en-IN")})
                      </span>
                    )}
                  </span>
                  {expanded.has(i) ? (
                    <ChevronUp className="h-4 w-4" />
                  ) : (
                    <ChevronDown className="h-4 w-4" />
                  )}
                </button>
                {expanded.has(i) && (
                  <div className="mt-2 grid grid-cols-3 gap-2 text-xs text-muted-foreground border-t pt-2">
                    <div>
                      Sharpe:{" "}
                      <span className="font-mono">
                        {e.blended_sharpe.toFixed(2)}
                      </span>
                    </div>
                    <div>
                      Allocation:{" "}
                      <span className="font-mono">
                        ₹{e.allocation.toLocaleString("en-IN")}
                      </span>
                    </div>
                    <div>
                      Reason:{" "}
                      <Badge variant="outline" className="text-xs">
                        {e.reason}
                      </Badge>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
