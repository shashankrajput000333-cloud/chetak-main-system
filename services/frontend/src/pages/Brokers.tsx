import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { formatTimeAgo, formatPercent } from "@/lib/formatters";
import {
  useBrokers,
  useBrokerTokenStatus,
} from "@/hooks/queries/useBrokers";
import { Landmark, Wifi, WifiOff, RefreshCw, Shield, Clock, Key } from "lucide-react";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
interface BrokerStatus {
  broker: string;
  connected: boolean;
  composite_score: number;
  latency_p50: number;
  fill_rate: number;
  error_rate: number;
  is_available: boolean;
}

interface TokenStatus {
  broker: string;
  has_token: boolean;
  token_status: string;
  obtained_at_ms: number;
  expires_at_ms: number;
}

// ---------------------------------------------------------------------------
// Broker metadata (display names, features)
// ---------------------------------------------------------------------------
const BROKER_META: Record<
  string,
  {
    displayName: string;
    shortName: string;
    autoLogin: boolean;
    color: string;
  }
> = {
  fyers: {
    displayName: "Fyers",
    shortName: "FY",
    autoLogin: true,
    color: "#00bcd4",
  },
  zerodha: {
    displayName: "Zerodha (Kite)",
    shortName: "ZR",
    autoLogin: false,
    color: "#e04e3f",
  },
  upstox: {
    displayName: "Upstox",
    shortName: "UP",
    autoLogin: true,
    color: "#6c3ce9",
  },
  shoonya: {
    displayName: "Shoonya (Finvasia)",
    shortName: "SN",
    autoLogin: true,
    color: "#0ea5e9",
  },
};

const BROKER_NAMES = ["fyers", "zerodha", "upstox", "shoonya"] as const;

// ---------------------------------------------------------------------------
// Helper: mask account ID
// ---------------------------------------------------------------------------
function maskAccountId(broker: string): string {
  const prefixes: Record<string, string> = {
    fyers: "FY",
    zerodha: "ZR",
    upstox: "UP",
    shoonya: "SN",
  };
  const prefix = prefixes[broker] ?? "XX";
  return `${prefix}****789`;
}

// ---------------------------------------------------------------------------
// Helper: connection status color + label
// ---------------------------------------------------------------------------
function getConnectionDisplay(connected: boolean, isAvailable: boolean) {
  if (connected) {
    return {
      label: "Connected",
      color: "text-[var(--color-profit)]",
      bgColor: "bg-[var(--color-profit)]",
      badgeVariant: "default" as const,
    };
  }
  if (isAvailable) {
    return {
      label: "Reconnecting",
      color: "text-[var(--color-warn)]",
      bgColor: "bg-[var(--color-warn)]",
      badgeVariant: "secondary" as const,
    };
  }
  return {
    label: "Disconnected",
    color: "text-[var(--color-loss)]",
    bgColor: "bg-[var(--color-loss)]",
    badgeVariant: "destructive" as const,
  };
}

// ---------------------------------------------------------------------------
// Token expiry countdown
// ---------------------------------------------------------------------------
function tokenExpiryDisplay(expiresAtMs: number): string {
  if (expiresAtMs === 0) return "No expiry set";
  const now = Date.now();
  const diff = expiresAtMs - now;
  if (diff <= 0) return "Expired";
  const hours = Math.floor(diff / 3_600_000);
  const minutes = Math.floor((diff % 3_600_000) / 60_000);
  if (hours > 0) return `${hours}h ${minutes}m remaining`;
  return `${minutes}m remaining`;
}

// ---------------------------------------------------------------------------
// BrokerCard component
// ---------------------------------------------------------------------------
function BrokerCard({ brokerName }: { brokerName: string }) {
  const { data: brokersData, isLoading: brokersLoading } = useBrokers();
  const { data: tokenData, isLoading: tokenLoading } =
    useBrokerTokenStatus(brokerName);
  const meta = BROKER_META[brokerName] ?? {
    displayName: brokerName,
    shortName: brokerName.slice(0, 2).toUpperCase(),
    autoLogin: false,
    color: "#8888a0",
  };

  const brokers = (brokersData as BrokerStatus[] | undefined) ?? [];
  const brokerStatus = brokers.find((b) => b.broker === brokerName);
  const token = tokenData as TokenStatus | undefined;
  const isLoading = brokersLoading || tokenLoading;

  const connected = brokerStatus?.connected ?? false;
  const isAvailable = brokerStatus?.is_available ?? false;
  const connectionDisplay = getConnectionDisplay(connected, isAvailable);

  if (isLoading) {
    return (
      <Card
        className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
        data-testid={`broker-card-${brokerName}`}
      >
        <CardContent className="p-4 space-y-3">
          <Skeleton className="h-6 w-32 bg-[var(--color-surface-2)]" />
          <Skeleton className="h-4 w-24 bg-[var(--color-surface-2)]" />
          <Skeleton className="h-20 w-full bg-[var(--color-surface-2)]" />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card
      className={cn(
        "bg-[var(--color-surface-1)] border-[var(--color-surface-3)]",
        "transition-all hover:border-[var(--color-primary)]/30",
      )}
      data-testid={`broker-card-${brokerName}`}
    >
      <CardHeader className="py-3 px-4 flex-row items-start justify-between">
        {/* Broker name + badge */}
        <div className="flex items-center gap-3">
          <div
            className="w-10 h-10 rounded-lg flex items-center justify-center font-bold text-sm text-white"
            style={{ backgroundColor: meta.color }}
          >
            {meta.shortName}
          </div>
          <div>
            <CardTitle className="text-sm font-semibold text-[var(--color-text-primary)]">
              {meta.displayName}
            </CardTitle>
            <span className="text-xs font-mono text-[var(--color-text-muted)]">
              {maskAccountId(brokerName)}
            </span>
          </div>
        </div>

        {/* Connection status badge */}
        <Badge
          variant={connectionDisplay.badgeVariant}
          className="text-[10px]"
          data-testid={`broker-status-${brokerName}`}
        >
          {connected ? (
            <Wifi className="w-3 h-3" />
          ) : isAvailable ? (
            <RefreshCw className="w-3 h-3 animate-spin" />
          ) : (
            <WifiOff className="w-3 h-3" />
          )}
          {connectionDisplay.label}
        </Badge>
      </CardHeader>

      <CardContent className="px-4 pb-2 space-y-3">
        {/* Scoring metrics */}
        <div className="grid grid-cols-2 gap-2">
          <div>
            <span className="text-[10px] uppercase text-[var(--color-text-muted)] tracking-wider">
              Score
            </span>
            <p className="font-mono text-sm text-[var(--color-text-primary)]">
              {formatPercent(brokerStatus?.composite_score ?? 0)}
            </p>
          </div>
          <div>
            <span className="text-[10px] uppercase text-[var(--color-text-muted)] tracking-wider">
              Fill Rate
            </span>
            <p className="font-mono text-sm text-[var(--color-text-primary)]">
              {formatPercent(brokerStatus?.fill_rate ?? 0)}
            </p>
          </div>
          <div>
            <span className="text-[10px] uppercase text-[var(--color-text-muted)] tracking-wider">
              Latency P50
            </span>
            <p className="font-mono text-sm text-[var(--color-text-primary)]">
              {(brokerStatus?.latency_p50 ?? 0).toFixed(0)}ms
            </p>
          </div>
          <div>
            <span className="text-[10px] uppercase text-[var(--color-text-muted)] tracking-wider">
              Error Rate
            </span>
            <p className="font-mono text-sm text-[var(--color-text-primary)]">
              {formatPercent(brokerStatus?.error_rate ?? 0)}
            </p>
          </div>
        </div>

        <Separator className="bg-[var(--color-surface-3)]" />

        {/* Token & Auth info */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <Key className="w-3 h-3 text-[var(--color-text-muted)]" />
              <span className="text-xs text-[var(--color-text-secondary)]">
                Token Status
              </span>
            </div>
            <Badge
              variant={token?.has_token ? "outline" : "destructive"}
              className="text-[10px]"
            >
              {token?.token_status ?? "not_obtained"}
            </Badge>
          </div>

          {token?.obtained_at_ms ? (
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5">
                <Clock className="w-3 h-3 text-[var(--color-text-muted)]" />
                <span className="text-xs text-[var(--color-text-secondary)]">
                  Last Connected
                </span>
              </div>
              <span className="text-xs font-mono text-[var(--color-text-primary)]">
                {formatTimeAgo(token.obtained_at_ms)}
              </span>
            </div>
          ) : null}

          {token?.expires_at_ms ? (
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-1.5">
                <Clock className="w-3 h-3 text-[var(--color-text-muted)]" />
                <span className="text-xs text-[var(--color-text-secondary)]">
                  Token Expiry
                </span>
              </div>
              <span
                className={cn(
                  "text-xs font-mono",
                  token.expires_at_ms - Date.now() < 3_600_000
                    ? "text-[var(--color-loss)]"
                    : "text-[var(--color-text-primary)]",
                )}
              >
                {tokenExpiryDisplay(token.expires_at_ms)}
              </span>
            </div>
          ) : null}
        </div>
      </CardContent>

      <CardFooter className="px-4 py-3 border-t border-[var(--color-surface-3)]">
        <div className="flex items-center justify-between w-full">
          <div className="flex items-center gap-1.5">
            <Shield className="w-3 h-3 text-[var(--color-text-muted)]" />
            <span className="text-xs text-[var(--color-text-secondary)]">
              Auto-Login
            </span>
          </div>
          <Badge
            variant={meta.autoLogin ? "outline" : "secondary"}
            className={cn(
              "text-[10px]",
              meta.autoLogin
                ? "border-[var(--color-profit)] text-[var(--color-profit)]"
                : "",
            )}
          >
            {meta.autoLogin ? "TOTP Configured" : "Manual OAuth"}
          </Badge>
        </div>
      </CardFooter>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Main Brokers Page
// ---------------------------------------------------------------------------

export default function Brokers() {
  const { data: brokersData } = useBrokers();
  const brokers = (brokersData as BrokerStatus[] | undefined) ?? [];
  const connectedCount = brokers.filter((b) => b.connected).length;
  const avgLatency =
    brokers.length > 0
      ? brokers.reduce((sum, b) => sum + (b.latency_p50 ?? 0), 0) / brokers.length
      : 0;
  const avgFillRate =
    brokers.length > 0
      ? brokers.reduce((sum, b) => sum + (b.fill_rate ?? 0), 0) / brokers.length
      : 0;

  return (
    <div className="p-4 space-y-4" data-testid="page-brokers">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="flex items-center justify-center w-9 h-9 rounded-lg bg-[var(--color-primary-muted)]">
            <Landmark className="w-4.5 h-4.5 text-[var(--color-primary)]" />
          </div>
          <div>
            <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
              Broker Connectivity
            </h1>
            <p className="text-xs text-[var(--color-text-secondary)]">
              Multi-broker execution layer · Auto-login · Smart order routing
            </p>
          </div>
        </div>

        {/* Summary metrics strip */}
        <div className="flex items-center gap-4">
          <div className="text-right">
            <p className="text-[10px] uppercase text-[var(--color-text-muted)] tracking-wider">Connected</p>
            <p className={cn(
              "text-sm font-mono font-semibold",
              connectedCount === BROKER_NAMES.length
                ? "text-[var(--color-profit)]"
                : connectedCount > 0
                  ? "text-[var(--color-warn)]"
                  : "text-[var(--color-loss)]",
            )}>
              {connectedCount}/{BROKER_NAMES.length}
            </p>
          </div>
          <div className="w-px h-8 bg-[var(--color-surface-3)]" />
          <div className="text-right">
            <p className="text-[10px] uppercase text-[var(--color-text-muted)] tracking-wider">Avg Latency</p>
            <p className="text-sm font-mono font-semibold text-[var(--color-text-primary)]">
              {avgLatency.toFixed(0)}ms
            </p>
          </div>
          <div className="w-px h-8 bg-[var(--color-surface-3)]" />
          <div className="text-right">
            <p className="text-[10px] uppercase text-[var(--color-text-muted)] tracking-wider">Avg Fill</p>
            <p className="text-sm font-mono font-semibold text-[var(--color-text-primary)]">
              {formatPercent(avgFillRate)}
            </p>
          </div>
        </div>
      </div>

      <Separator className="bg-[var(--color-surface-3)]" />

      {/* Broker cards grid */}
      <div
        className="grid grid-cols-1 md:grid-cols-2 gap-4"
        data-testid="broker-grid"
      >
        {BROKER_NAMES.map((name) => (
          <BrokerCard key={name} brokerName={name} />
        ))}
      </div>
    </div>
  );
}
