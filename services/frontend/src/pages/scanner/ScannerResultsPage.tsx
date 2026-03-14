import { useQuery } from "@tanstack/react-query";
import { ScanSearch, MessageSquare } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { marketApi } from "@/api/endpoints/market";

export default function ScannerResultsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ["scanner", "premarket"],
    queryFn: () => marketApi.getPremarketScanner(),
    retry: false,
  });

  const results = data ?? [];

  return (
    <div className="space-y-6" data-testid="scanner-results-page">
      <h1 className="flex items-center gap-2 text-2xl font-semibold">
        <ScanSearch className="h-6 w-6" /> Scanner Results
      </h1>
      <p className="text-muted-foreground">
        Pre-market and intraday stock scanner results
      </p>

      {isLoading && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-32 rounded-xl" />
          ))}
        </div>
      )}

      {!isLoading && results.length === 0 && (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-16 text-muted-foreground">
            <MessageSquare className="mb-3 h-10 w-10 opacity-40" />
            <p className="text-sm font-medium">
              Use AI Chat to run scanner
            </p>
            <p className="mt-1 text-xs">
              No scanner results available yet.
            </p>
          </CardContent>
        </Card>
      )}

      {results.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {results.map((r, i) => {
            const signalColor =
              r.signal_type === "bullish"
                ? "text-profit border-profit/50"
                : r.signal_type === "bearish"
                  ? "text-loss border-loss/50"
                  : "text-muted-foreground";

            return (
              <Card key={`${r.symbol}-${i}`}>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center justify-between text-sm">
                    <span className="font-semibold">{r.symbol}</span>
                    <Badge
                      variant="outline"
                      className={cn("text-[10px] uppercase", signalColor)}
                    >
                      {r.signal_type}
                    </Badge>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-muted-foreground">
                      Score
                    </span>
                    <span className="font-mono-price text-sm font-medium">
                      {r.score.toFixed(2)}
                    </span>
                  </div>

                  {r.reason && (
                    <p className="text-xs text-muted-foreground leading-relaxed">
                      {r.reason}
                    </p>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
