import { useState, useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpDown, Search } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { intelligenceApi } from "@/lib/api";

interface LeaderboardEntry {
  rank: number;
  strategy_type: string;
  symbol: string;
  blended_sharpe: number;
  pnl_20d: number;
  win_rate: number;
  allocation: number;
  active: boolean;
  reason: string;
}

type SortKey = "rank" | "blended_sharpe" | "allocation" | "pnl_20d" | "win_rate";

export default function LeaderboardTable() {
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("rank");
  const [sortAsc, setSortAsc] = useState(true);

  const { data: entries = [], isLoading } = useQuery({
    queryKey: ["intelligence", "leaderboard"],
    queryFn: async () => {
      const res = await intelligenceApi.getLeaderboard();
      return (res.data ?? []) as LeaderboardEntry[];
    },
    refetchInterval: 60_000,
  });

  const sorted = useMemo(() => {
    const filtered = entries.filter(
      (e) =>
        e.strategy_type.toLowerCase().includes(search.toLowerCase()) ||
        e.symbol.toLowerCase().includes(search.toLowerCase()),
    );
    return [...filtered].sort((a, b) => {
      const mul = sortAsc ? 1 : -1;
      return mul * ((a[sortKey] ?? 0) - (b[sortKey] ?? 0));
    });
  }, [entries, search, sortKey, sortAsc]);

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) setSortAsc(!sortAsc);
    else {
      setSortKey(key);
      setSortAsc(true);
    }
  };

  const statusBadge = (entry: LeaderboardEntry) => {
    if (entry.reason === "emergency_disable")
      return <Badge variant="destructive">Emergency</Badge>;
    if (!entry.active) return <Badge variant="secondary">Benched</Badge>;
    return <Badge className="bg-emerald-600 text-white">Active</Badge>;
  };

  const SortHeader = ({
    label,
    sortKeyName,
  }: {
    label: string;
    sortKeyName: SortKey;
  }) => (
    <Button
      variant="ghost"
      size="sm"
      className="-ml-3 h-8"
      onClick={() => toggleSort(sortKeyName)}
    >
      {label} <ArrowUpDown className="ml-1 h-3 w-3" />
    </Button>
  );

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium">
          Strategy × Symbol Leaderboard
        </CardTitle>
        <div className="relative w-64">
          <Search className="absolute left-2 top-2.5 h-4 w-4 text-muted-foreground" />
          <Input
            placeholder="Search strategy or symbol..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="pl-8 h-9"
          />
        </div>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="flex h-48 items-center justify-center text-muted-foreground text-sm">
            Loading...
          </div>
        ) : sorted.length === 0 ? (
          <div className="flex h-48 items-center justify-center text-muted-foreground text-sm">
            No autopilot data yet — runs daily at 17:30 IST
          </div>
        ) : (
          <div className="max-h-[500px] overflow-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead className="w-12">
                    <SortHeader label="#" sortKeyName="rank" />
                  </TableHead>
                  <TableHead>Strategy</TableHead>
                  <TableHead>Symbol</TableHead>
                  <TableHead>
                    <SortHeader label="Sharpe" sortKeyName="blended_sharpe" />
                  </TableHead>
                  <TableHead>
                    <SortHeader label="20d P&L" sortKeyName="pnl_20d" />
                  </TableHead>
                  <TableHead>
                    <SortHeader label="Win Rate" sortKeyName="win_rate" />
                  </TableHead>
                  <TableHead>
                    <SortHeader label="Allocation" sortKeyName="allocation" />
                  </TableHead>
                  <TableHead>Status</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {sorted.map((e) => (
                  <TableRow
                    key={`${e.strategy_type}-${e.symbol}`}
                    className={cn(!e.active && "opacity-50")}
                  >
                    <TableCell className="font-mono text-xs">
                      {e.rank}
                    </TableCell>
                    <TableCell className="font-medium text-xs">
                      {e.strategy_type}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {e.symbol.replace("NSE:", "")}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {e.blended_sharpe.toFixed(2)}
                    </TableCell>
                    <TableCell
                      className={cn(
                        "font-mono text-xs",
                        e.pnl_20d >= 0 ? "text-emerald-500" : "text-red-500",
                      )}
                    >
                      ₹{Math.abs(e.pnl_20d).toLocaleString("en-IN")}
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      {(e.win_rate * 100).toFixed(1)}%
                    </TableCell>
                    <TableCell className="font-mono text-xs">
                      ₹{e.allocation.toLocaleString("en-IN")}
                    </TableCell>
                    <TableCell>{statusBadge(e)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
