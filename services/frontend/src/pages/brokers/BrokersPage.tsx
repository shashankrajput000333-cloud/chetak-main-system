import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Wifi, Loader2 } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import { brokersApi } from "@/lib/api";
import CredentialModal from "./components/CredentialModal";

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
  const queryClient = useQueryClient();
  const [credentialBroker, setCredentialBroker] = useState<BrokerCard | null>(null);
  const [feedback, setFeedback] = useState<{ type: "success" | "error"; message: string } | null>(null);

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

  const credentialMutation = useMutation({
    mutationFn: (args: { broker: string; creds: { api_key?: string; api_secret?: string; totp_secret?: string } }) =>
      brokersApi.updateCredentials(args.broker, args.creds),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["brokers"] });
      setFeedback({ type: "success", message: "Credentials saved successfully" });
      setCredentialBroker(null);
      setTimeout(() => setFeedback(null), 3000);
    },
    onError: (err: Error) => {
      setFeedback({ type: "error", message: err.message || "Failed to save credentials" });
    },
  });

  const testMutation = useMutation({
    mutationFn: (broker: string) => brokersApi.testConnection(broker),
    onSuccess: (res) => {
      const connected = res.data?.connected;
      setFeedback({ type: connected ? "success" : "error", message: connected ? "Connection test passed!" : "Connection test failed" });
      queryClient.invalidateQueries({ queryKey: ["brokers"] });
      setTimeout(() => setFeedback(null), 3000);
    },
    onError: (err: Error) => {
      setFeedback({ type: "error", message: err.message || "Connection test failed" });
    },
  });

  const handleSave = async (credentials: { apiKey: string; apiSecret: string; totpSecret?: string }) => {
    if (!credentialBroker) return;
    credentialMutation.mutate({
      broker: credentialBroker.name,
      creds: { api_key: credentials.apiKey, api_secret: credentials.apiSecret, totp_secret: credentials.totpSecret || undefined },
    });
  };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Brokers</h1>

      {feedback && (
        <div className={cn(
          "rounded-lg border px-4 py-2 text-sm",
          feedback.type === "success" ? "border-profit/30 bg-profit/5 text-profit" : "border-loss/30 bg-loss/5 text-loss",
        )}>
          {feedback.message}
        </div>
      )}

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

              <div className="mt-4 flex gap-2">
                <Button variant="outline" size="sm" className="flex-1" onClick={() => setCredentialBroker(broker)}>
                  <KeyRound className="mr-1 h-3.5 w-3.5" /> Credentials
                </Button>
                <Button variant="ghost" size="icon" onClick={() => testMutation.mutate(broker.name)} disabled={testMutation.isPending} title="Test connection">
                  {testMutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : <Wifi className="h-4 w-4" />}
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>

      {credentialBroker && (
        <CredentialModal
          open={!!credentialBroker}
          onClose={() => setCredentialBroker(null)}
          brokerName={credentialBroker.name}
          brokerDisplayName={credentialBroker.display_name}
          onSave={handleSave}
        />
      )}
    </div>
  );
}
