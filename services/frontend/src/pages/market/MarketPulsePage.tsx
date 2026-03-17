import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "motion/react";
import { CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { CardSpotlight } from "@/components/ui/card-spotlight";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { marketApi, type BhavcopyRow, type PremarketScannerResult, type DataStatus } from "@/api/endpoints/market";
import { mlApi, type RegimeState, type RegimeType } from "@/api/endpoints/ml";
import { Search } from "lucide-react";

const REGIME_BADGE: Record<RegimeType, { label: string; className: string }> = {
  low_vol: { label: "Low Volatility", className: "bg-profit/15 text-profit border-profit/30" },
  trending: { label: "Trending", className: "bg-blue-500/15 text-blue-400 border-blue-500/30" },
  high_vol: { label: "High Volatility", className: "bg-amber-500/15 text-amber-400 border-amber-500/30" },
  crisis: { label: "Crisis", className: "bg-loss/15 text-loss border-loss/30" },
  unknown: { label: "Unknown", className: "bg-muted text-muted-foreground border-muted-foreground/30" },
};

export default function MarketPulsePage() {
  const [filter, setFilter] = useState("");

  const { data: scanner, isLoading: scannerLoading } = useQuery<PremarketScannerResult[]>({
    queryKey: ["premarket-scanner"],
    queryFn: () => marketApi.getPremarketScanner(),
    staleTime: 60_000,
    refetchInterval: 60_000,
  });

  const { data: bhavcopy, isLoading: bhavcopyLoading } = useQuery<BhavcopyRow[]>({
    queryKey: ["bhavcopy"],
    queryFn: () => marketApi.getBhavcopy(),
    staleTime: 60_000,
  });

  const { data: dataStatus } = useQuery<DataStatus>({
    queryKey: ["data-status"],
    queryFn: () => marketApi.getDataStatus(),
    staleTime: 60_000,
  });

  const { data: regimeRes } = useQuery({
    queryKey: ["regime-state"],
    queryFn: () => mlApi.getRegimeState(),
    refetchInterval: 30_000,
    retry: 1,
  });

  const regimeState: RegimeState | null = regimeRes?.data ?? null;

  const filteredBhavcopy = (bhavcopy ?? []).filter(
    (r) => !filter || r.symbol.toLowerCase().includes(filter.toLowerCase()),
  );

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <motion.div
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
        >
          <h1 className="text-2xl font-semibold">Market Pulse</h1>
          <p className="text-sm text-muted-foreground">
            Live market data, scanner results, and data quality
          </p>
        </motion.div>
        <motion.div
          className="flex items-center gap-3 text-xs text-muted-foreground"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.2 }}
        >
          {regimeState && (() => {
            const info = REGIME_BADGE[regimeState.regime] ?? REGIME_BADGE.unknown;
            return (
              <Badge className={cn("border text-[10px]", info.className)}>
                {info.label}
              </Badge>
            );
          })()}
          {dataStatus && (
            <>
              <span>{dataStatus.symbols_tracked} symbols</span>
              <Badge variant={dataStatus.health === "GOOD" ? "default" : "secondary"} className="text-[10px]">
                {dataStatus.health}
              </Badge>
            </>
          )}
        </motion.div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* Pre-market Scanner */}
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.06 }}
        >
          <CardSpotlight>
            <CardHeader className="pb-3">
              <CardTitle className="text-sm font-medium">Pre-Market Scanner</CardTitle>
            </CardHeader>
            <CardContent>
              {scannerLoading ? (
                <div className="space-y-2">
                  {Array.from({ length: 5 }).map((_, i) => (
                    <Skeleton key={i} className="h-6 w-full" />
                  ))}
                </div>
              ) : !scanner || scanner.length === 0 ? (
                <p className="text-sm text-muted-foreground">No scanner results available</p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Symbol</TableHead>
                      <TableHead>Signal</TableHead>
                      <TableHead className="text-right">Score</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {scanner.slice(0, 15).map((r) => (
                      <TableRow key={r.symbol}>
                        <TableCell className="font-medium">{r.symbol}</TableCell>
                        <TableCell>
                          <Badge variant="outline" className="text-[10px]">{r.signal_type}</Badge>
                        </TableCell>
                        <TableCell className={cn(
                          "text-right font-mono-price",
                          r.score > 0.7 ? "text-profit" : r.score > 0.4 ? "text-foreground" : "text-muted-foreground",
                        )}>
                          {r.score.toFixed(2)}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </CardSpotlight>
        </motion.div>

        {/* Bhavcopy / Delivery % */}
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.12 }}
        >
          <CardSpotlight>
            <CardHeader className="pb-3">
              <div className="flex items-center justify-between">
                <CardTitle className="text-sm font-medium">Bhavcopy — Delivery %</CardTitle>
                <div className="relative w-40">
                  <Search className="absolute left-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
                  <Input
                    className="h-7 pl-7 text-xs"
                    placeholder="Filter symbol..."
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                  />
                </div>
              </div>
            </CardHeader>
            <CardContent>
              {bhavcopyLoading ? (
                <div className="space-y-2">
                  {Array.from({ length: 5 }).map((_, i) => (
                    <Skeleton key={i} className="h-6 w-full" />
                  ))}
                </div>
              ) : filteredBhavcopy.length === 0 ? (
                <p className="text-sm text-muted-foreground">No bhavcopy data available</p>
              ) : (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Symbol</TableHead>
                      <TableHead className="text-right">Close</TableHead>
                      <TableHead className="text-right">Volume</TableHead>
                      <TableHead className="text-right">Delivery %</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {filteredBhavcopy.slice(0, 20).map((r) => (
                      <TableRow key={r.symbol}>
                        <TableCell className="font-medium">{r.symbol}</TableCell>
                        <TableCell className="text-right font-mono-price">{r.close.toFixed(2)}</TableCell>
                        <TableCell className="text-right font-mono-price">{(r.volume / 1000).toFixed(0)}K</TableCell>
                        <TableCell className={cn(
                          "text-right font-mono-price font-medium",
                          r.delivery_pct > 50 ? "text-profit" : "text-foreground",
                        )}>
                          {r.delivery_pct.toFixed(1)}%
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              )}
            </CardContent>
          </CardSpotlight>
        </motion.div>
      </div>
    </div>
  );
}
