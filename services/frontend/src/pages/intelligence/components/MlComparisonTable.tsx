import { useQuery } from "@tanstack/react-query";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { intelligenceApi } from "@/lib/api";

interface MlEntry {
  symbol: string;
  champion_model: string;
  accuracy_pct: number;
  prediction_count: number;
  pnl_attribution: number;
  challenger: string | null;
}

export default function MlComparisonTable() {
  const { data: models = [] } = useQuery({
    queryKey: ["intelligence", "ml-comparison"],
    queryFn: async () => {
      const res = await intelligenceApi.getMlComparison();
      return (res.data ?? []) as MlEntry[];
    },
    refetchInterval: 60_000,
  });

  return (
    <Card>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium">
          ML Model Comparison
        </CardTitle>
      </CardHeader>
      <CardContent>
        {models.length === 0 ? (
          <div className="flex h-32 items-center justify-center text-sm text-muted-foreground">
            No ML models active
          </div>
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Symbol</TableHead>
                <TableHead>Champion</TableHead>
                <TableHead>Accuracy</TableHead>
                <TableHead>Predictions</TableHead>
                <TableHead>P&L</TableHead>
                <TableHead>Challenger</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {models.map((m) => (
                <TableRow key={m.symbol}>
                  <TableCell className="font-mono text-xs">
                    {m.symbol.replace("NSE:", "")}
                  </TableCell>
                  <TableCell>
                    <Badge variant="outline">{m.champion_model}</Badge>
                  </TableCell>
                  <TableCell className="font-mono text-xs">
                    {m.accuracy_pct.toFixed(1)}%
                  </TableCell>
                  <TableCell className="font-mono text-xs">
                    {m.prediction_count}
                  </TableCell>
                  <TableCell className="font-mono text-xs">
                    ₹{m.pnl_attribution.toLocaleString("en-IN")}
                  </TableCell>
                  <TableCell>
                    {m.challenger ? (
                      <Badge variant="secondary">{m.challenger}</Badge>
                    ) : (
                      "—"
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </CardContent>
    </Card>
  );
}
