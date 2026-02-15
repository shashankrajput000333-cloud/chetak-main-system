import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Wifi } from "lucide-react";
import { Button, Card } from "@/components/ui";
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
  fyers: "bg-indigo-500/20 text-indigo-400",
  zerodha: "bg-orange-500/20 text-orange-400",
  upstox: "bg-emerald-500/20 text-emerald-400",
  shoonya: "bg-sky-500/20 text-sky-400",
};

function mapBrokerToDisplay(broker: string): string {
  return broker.charAt(0).toUpperCase() + broker.slice(1);
}

export default function BrokersPage() {
  const queryClient = useQueryClient();
  const [credentialBroker, setCredentialBroker] = useState<BrokerCard | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState<string | null>(null);

  const { data: brokersRes, isError } = useQuery({
    queryKey: ["brokers"],
    queryFn: () => brokersApi.list(),
  });

  const brokers: BrokerCard[] = (() => {
    if (!isError && brokersRes?.data && Array.isArray(brokersRes.data)) {
      return (brokersRes.data as { broker: string; connected: boolean; symbols?: number; last_tick?: string }[]).map(
        (b) => ({
          name: b.broker?.toLowerCase() ?? "",
          display_name: mapBrokerToDisplay(b.broker ?? ""),
          connected: b.connected ?? false,
          symbols_count: b.symbols ?? 0,
          last_tick: b.last_tick ?? "N/A",
        })
      );
    }
    return MOCK_BROKERS;
  })();

  const credentialMutation = useMutation({
    mutationFn: (args: { broker: string; creds: { api_key?: string; api_secret?: string; totp_secret?: string } }) =>
      brokersApi.updateCredentials(args.broker, args.creds),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["brokers"] });
      setSaveSuccess("Credentials saved successfully");
      setSaveError(null);
      setTimeout(() => setSaveSuccess(null), 3000);
      setCredentialBroker(null);
    },
    onError: (err: Error) => {
      setSaveError(err.message || "Failed to save credentials");
      setSaveSuccess(null);
    },
  });

  const testConnectionMutation = useMutation({
    mutationFn: (broker: string) => brokersApi.testConnection(broker),
    onSuccess: (res) => {
      const connected = res.data?.connected;
      setSaveSuccess(connected ? "Connection test passed!" : "Connection test failed");
      queryClient.invalidateQueries({ queryKey: ["brokers"] });
      setTimeout(() => setSaveSuccess(null), 3000);
    },
    onError: (err: Error) => {
      setSaveError(err.message || "Connection test failed");
    },
  });

  const handleSaveCredentials = async (credentials: {
    apiKey: string;
    apiSecret: string;
    totpSecret?: string;
  }) => {
    if (!credentialBroker) return;
    credentialMutation.mutate({
      broker: credentialBroker.name,
      creds: {
        api_key: credentials.apiKey,
        api_secret: credentials.apiSecret,
        totp_secret: credentials.totpSecret || undefined,
      },
    });
  };

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold text-slate-100">Brokers</h1>

      {saveSuccess && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-2 text-sm text-emerald-400">
          {saveSuccess}
        </div>
      )}
      {saveError && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-2 text-sm text-red-400">
          {saveError}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {brokers.map((broker) => (
            <Card key={broker.name} className="flex flex-col">
              <div className="flex items-start justify-between gap-3">
                <div
                  className={`flex h-12 w-12 shrink-0 items-center justify-center rounded-full font-bold text-lg ${
                    BROKER_COLORS[broker.name] ?? "bg-surface-700 text-slate-400"
                  }`}
                >
                  {broker.display_name.charAt(0)}
                </div>
                <div className="min-w-0 flex-1">
                  <h3 className="font-semibold text-slate-200">{broker.display_name}</h3>
                  <div className="mt-1 flex items-center gap-1.5">
                    <span
                      className={`h-2 w-2 shrink-0 rounded-full ${
                        broker.connected ? "bg-emerald-500" : "bg-red-500"
                      }`}
                      aria-hidden
                    />
                    <span className="text-sm text-slate-400">
                      {broker.connected ? "Connected" : "Disconnected"}
                    </span>
                  </div>
                </div>
              </div>

              <div className="mt-4 space-y-2 border-t border-slate-700/50 pt-4">
                <div className="flex justify-between text-sm">
                  <span className="text-slate-400">Subscribed symbols</span>
                  <span className="font-mono-price text-slate-200">{broker.symbols_count}</span>
                </div>
                <div className="flex justify-between text-sm">
                  <span className="text-slate-400">Last tick</span>
                  <span className="font-mono-price text-slate-200">{broker.last_tick}</span>
                </div>
              </div>

              <div className="mt-4 flex gap-2">
                <Button
                  variant="secondary"
                  size="sm"
                  className="flex-1"
                  onClick={() => setCredentialBroker(broker)}
                >
                  <KeyRound className="h-4 w-4" />
                  Credentials
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => testConnectionMutation.mutate(broker.name)}
                  loading={testConnectionMutation.isPending}
                  title="Test connection"
                >
                  <Wifi className="h-4 w-4" />
                </Button>
              </div>
            </Card>
          ))}
        </div>

      {credentialBroker && (
        <CredentialModal
          open={!!credentialBroker}
          onClose={() => setCredentialBroker(null)}
          brokerName={credentialBroker.name}
          brokerDisplayName={credentialBroker.display_name}
          onSave={handleSaveCredentials}
        />
      )}
    </div>
  );
}
