import { useState, useEffect } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { CandlestickChart, VolumeChart } from "@/components/charts";
import { useMarketData } from "@/hooks/useMarketData";
import { useUIStore } from "@/stores/uiStore";

const SYMBOLS = ["NIFTY", "BANKNIFTY", "RELIANCE", "TCS", "INFY", "HDFCBANK"];

export function LiveChart() {
  const [symbol, setSymbol] = useState("NIFTY");
  const linkedSymbol = useUIStore((s) => s.linkedSymbol);

  // Respond to security-group linking
  useEffect(() => {
    if (linkedSymbol && SYMBOLS.includes(linkedSymbol)) {
      setSymbol(linkedSymbol);
    }
  }, [linkedSymbol]);

  useMarketData([symbol]);

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Live Chart — {symbol}
        </CardTitle>
        <ToggleGroup
          type="single"
          value={symbol}
          onValueChange={(v) => v && setSymbol(v)}
          className="gap-0.5"
        >
          {SYMBOLS.map((sym) => (
            <ToggleGroupItem
              key={sym}
              value={sym}
              size="sm"
              className="h-6 px-2 text-[11px]"
            >
              {sym}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </CardHeader>
      <CardContent className="flex flex-1 flex-col gap-2 pt-0">
        <div className="flex-1 min-h-0">
          <CandlestickChart symbol={symbol} height={280} />
        </div>
        <VolumeChart symbol={symbol} height={80} />
      </CardContent>
    </Card>
  );
}
