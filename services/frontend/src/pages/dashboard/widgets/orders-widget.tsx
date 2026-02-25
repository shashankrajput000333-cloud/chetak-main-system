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
import { cn } from "@/lib/utils";
import type { Order } from "@/lib/types";

function statusVariant(status: string) {
  const s = status?.toLowerCase() ?? "";
  if (s === "filled" || s === "executed") return "default" as const;
  if (s === "pending" || s === "open" || s === "submitted") return "outline" as const;
  if (s === "cancelled" || s === "canceled" || s === "rejected") return "secondary" as const;
  return "destructive" as const;
}

function formatTime(iso?: string) {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleTimeString("en-IN", {
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch {
    return "—";
  }
}

interface OrdersWidgetProps {
  orders: Order[];
}

export function OrdersWidget({ orders }: OrdersWidgetProps) {
  const recent = orders.slice(0, 10);

  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex flex-row items-center justify-between pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Recent Orders
        </CardTitle>
        <span className="text-xs font-mono text-muted-foreground">{orders.length} total</span>
      </CardHeader>
      <CardContent className="flex-1 overflow-auto pt-0">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="text-xs">Time</TableHead>
              <TableHead className="text-xs">Symbol</TableHead>
              <TableHead className="text-xs">Side</TableHead>
              <TableHead className="text-xs text-right">Qty</TableHead>
              <TableHead className="text-xs">Status</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {recent.length === 0 ? (
              <TableRow>
                <TableCell colSpan={5} className="py-6 text-center text-sm text-muted-foreground">
                  No recent orders
                </TableCell>
              </TableRow>
            ) : (
              recent.map((o) => (
                <TableRow key={o.id}>
                  <TableCell className="font-mono text-xs">{formatTime(o.created_at)}</TableCell>
                  <TableCell className="font-medium text-sm">{o.symbol}</TableCell>
                  <TableCell>
                    <span className={cn(
                      "text-sm font-medium",
                      o.side?.toLowerCase() === "buy" ? "text-profit" : "text-loss",
                    )}>
                      {o.side}
                    </span>
                  </TableCell>
                  <TableCell className="text-right font-mono text-sm">{o.quantity}</TableCell>
                  <TableCell>
                    <Badge variant={statusVariant(o.status)} className="text-[10px]">
                      {o.status}
                    </Badge>
                  </TableCell>
                </TableRow>
              ))
            )}
          </TableBody>
        </Table>
      </CardContent>
    </Card>
  );
}
