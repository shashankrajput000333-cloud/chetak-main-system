import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { analyticsApi, type SentimentResponse } from "@/api/endpoints/analytics";

function SentimentGauge({ score }: { score: number }) {
  const label = score > 0.3 ? "Bullish" : score < -0.3 ? "Bearish" : "Neutral";
  const color = score > 0.3 ? "text-profit" : score < -0.3 ? "text-loss" : "text-muted-foreground";

  return (
    <div className="text-center space-y-2">
      <p className="text-xs text-muted-foreground uppercase tracking-wide">Market Sentiment</p>
      <p className={cn("text-3xl font-bold font-mono-price", color)}>
        {score >= 0 ? "+" : ""}{score.toFixed(2)}
      </p>
      <Badge variant="outline" className={cn("text-xs", color)}>{label}</Badge>
    </div>
  );
}

export default function SentimentPage() {
  const { data: sentiment, isLoading } = useQuery<SentimentResponse>({
    queryKey: ["sentiment"],
    queryFn: () => analyticsApi.getSentiment(),
    staleTime: 60_000,
    refetchInterval: 60_000,
  });

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Sentiment</h1>
        <p className="text-sm text-muted-foreground">
          FinBERT NLP sentiment scores and news headlines
        </p>
      </div>

      {isLoading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-48" />
          <Skeleton className="h-48" />
        </div>
      ) : !sentiment ? (
        <Card>
          <CardContent className="py-12 text-center text-muted-foreground">
            No sentiment data available. The FinBERT pipeline runs periodically.
          </CardContent>
        </Card>
      ) : (
        <>
          {/* Sentiment Gauge */}
          <Card>
            <CardContent className="py-6">
              <SentimentGauge score={sentiment.market_score} />
            </CardContent>
          </Card>

          <div className="grid gap-4 lg:grid-cols-2">
            {/* Per-Symbol Sentiment */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-sm font-medium">Per-Symbol Sentiment</CardTitle>
              </CardHeader>
              <CardContent>
                {sentiment.symbols.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No symbol-level data</p>
                ) : (
                  <div className="space-y-1.5">
                    {sentiment.symbols.map((s) => (
                      <div key={s.symbol} className="flex items-center justify-between text-sm">
                        <div className="flex items-center gap-2">
                          <span className="font-medium">{s.symbol}</span>
                          <span className="text-xs text-muted-foreground">{s.article_count} articles</span>
                        </div>
                        <div className="flex items-center gap-2">
                          <span className={cn(
                            "font-mono-price text-xs",
                            s.score > 0.3 ? "text-profit" : s.score < -0.3 ? "text-loss" : "text-muted-foreground",
                          )}>
                            {s.score >= 0 ? "+" : ""}{s.score.toFixed(2)}
                          </span>
                          <Badge variant="outline" className="text-[10px]">{s.direction}</Badge>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>

            {/* News Headlines */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-sm font-medium">News Headlines</CardTitle>
              </CardHeader>
              <CardContent>
                {sentiment.headlines.length === 0 ? (
                  <p className="text-sm text-muted-foreground">No recent headlines</p>
                ) : (
                  <div className="space-y-2">
                    {sentiment.headlines.slice(0, 10).map((h, i) => (
                      <div key={i} className="flex items-start justify-between gap-2 text-sm">
                        <div className="min-w-0">
                          <p className="truncate">{h.title}</p>
                          {h.source && <p className="text-xs text-muted-foreground">{h.source}</p>}
                        </div>
                        <Badge
                          variant="outline"
                          className={cn(
                            "shrink-0 text-[10px]",
                            h.score > 0 ? "text-profit border-profit/30" : "text-loss border-loss/30",
                          )}
                        >
                          {h.score >= 0 ? "+" : ""}{h.score.toFixed(2)}
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
