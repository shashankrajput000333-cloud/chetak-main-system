import { useQuery } from "@tanstack/react-query";
import { MessageSquare } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import { brokersApi } from "@/lib/api";

interface BrokerCard {
  name: string;
  display_name: string;
  connected: boolean;
  symbols_count: number;
  last_tick: string;
}

const MOCK_BROKERS: BrokerCard[] = [
  { name: "fyers", display_name: "Fyers", connected: true, symbols_count: 120, last_tick: "2s ago" },
  { name: "zerodha", display_name: "Zerodha", connected: false, symbols_count: 0, last_tick: "N/A" },
  { name: "upstox", display_name: "Upstox", connected: true, symbols_count: 85, last_tick: "1s ago" },
  { name: "shoonya", display_name: "Shoonya", connected: false, symbols_count: 0, last_tick: "N/A" },
];

const BROKER_COLORS: Record<string, string> = {
  fyers: "bg-primary/20 text-primary",
  zerodha: "bg-orange-500/20 text-orange-400",
  upstox: "bg-profit/20 text-profit",
  shoonya: "bg-sky-500/20 text-sky-400",
};

export default function BrokersPage() {
  const { data: brokersRes, isError } = useQuery({
    queryKey: ["brokers"],
    queryFn: () => brokersApi.list(),
  });

  const brokers: BrokerCard[] = (() => {
    if (!isError && brokersRes?.data && Array.isArray(brokersRes.data)) {
      return (brokersRes.data as { broker: string; connected: boolean; symbols?: number; last_tick?: string }[]).map(
        (b) => ({
          name: b.broker?.toLowerCase() ?? "",
          display_name: (b.broker ?? "").charAt(0).toUpperCase() + (b.broker ?? "").slice(1),
          connected: b.connected ?? false,
          symbols_count: b.symbols ?? 0,
          last_tick: b.last_tick ?? "N/A",
        }),
      );
    }
    return MOCK_BROKERS;
  })();

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Brokers</h1>

      <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
        <MessageSquare className="h-4 w-4" /> Use AI Chat to manage broker connections and credentials.
      </p>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {brokers.map((broker) => (
          <Card key={broker.name}>
            <CardContent className="flex flex-col pt-6">
              <div className="flex items-start justify-between gap-3">
                <div className={cn("flex h-12 w-12 shrink-0 items-center justify-center rounded-full text-lg font-bold", BROKER_COLORS[broker.name] ?? "bg-muted text-muted-foreground")}>
                  {broker.display_name.charAt(0)}
                </div>
                <div className="min-w-0 flex-1">
                  <h3 className="font-semibold">{broker.display_name}</h3>
                  <div className="mt-1 flex items-center gap-1.5">
                    <span className={cn("h-2 w-2 shrink-0 rounded-full", broker.connected ? "bg-profit" : "bg-loss")} />
                    <span className="text-sm text-muted-foreground">
                      {broker.connected ? "Connected" : "Disconnected"}
                    </span>
                  </div>
                </div>
              </div>

              <div className="mt-4 space-y-2 border-t pt-4">
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">Subscribed symbols</span>
                  <span className="font-mono tabular-nums">{broker.symbols_count}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-muted-foreground">Last tick</span>
                  <span className="font-mono tabular-nums">{broker.last_tick}</span>
                </div>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
