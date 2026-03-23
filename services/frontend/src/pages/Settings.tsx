import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardFooter,
} from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { formatINR } from "@/lib/formatters";
import { useAuthStore } from "@/stores/auth.store";
import { useUIStore, type Density } from "@/stores/ui.store";
import { useSystemHealth } from "@/hooks/queries/useSystem";
import { useRiskMetrics, useKillSwitchStatus } from "@/hooks/queries/useRisk";
import { API_BASE_URL } from "@/config";
import {
  Settings as SettingsIcon,
  User,
  Shield,
  Layout,
  Server,
  MessageSquare,
  Database,
  Cpu,
  HardDrive,
} from "lucide-react";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
interface SystemHealthData {
  containers: Array<{
    name: string;
    codename: string;
    status: string;
    port: number | null;
  }>;
  celery: { workers: number; active_tasks: number; queued_tasks: number };
  kafka: { connected: boolean; consumer_lag: number };
  database: { connected: boolean; pool_size: number; pool_free: number };
  redis: { connected: boolean; used_memory_mb: number };
  overall: string;
}

interface RiskMetricsData {
  daily_loss_limit?: number;
  max_position_size?: number;
  max_order_value?: number;
  otr_limit?: number;
  [key: string]: unknown;
}

interface KillSwitchData {
  active: boolean;
  triggered_at?: string;
  reason?: string;
}

// ---------------------------------------------------------------------------
// Helper: masked token display
// ---------------------------------------------------------------------------
function maskToken(token: string): string {
  if (!token || token.length < 12) return "Not set";
  return `${token.slice(0, 6)}...${token.slice(-4)}`;
}

// ---------------------------------------------------------------------------
// Section: Account Info
// ---------------------------------------------------------------------------
function AccountSection() {
  const username = useAuthStore((s) => s.username);
  const role = useAuthStore((s) => s.role);
  const token = useAuthStore((s) => s.token);

  const rows = [
    { label: "Username", value: username || "admin" },
    { label: "Role", value: role || "admin", isBadge: true },
    { label: "API Base URL", value: API_BASE_URL, isMono: true },
    { label: "JWT Token", value: maskToken(token), isMono: true },
  ];

  return (
    <Card
      className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
      data-testid="settings-account"
    >
      <CardHeader className="py-3 px-4">
        <div className="flex items-center gap-2">
          <User className="w-4 h-4 text-[var(--color-primary)]" />
          <CardTitle className="text-sm font-medium text-[var(--color-text-primary)]">
            Account
          </CardTitle>
        </div>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        <div className="space-y-3">
          {rows.map((row) => (
            <div key={row.label} className="flex items-center justify-between">
              <span className="text-sm text-[var(--color-text-secondary)]">
                {row.label}
              </span>
              {row.isBadge ? (
                <Badge variant="outline" className="text-xs uppercase">
                  {row.value}
                </Badge>
              ) : (
                <span
                  className={cn(
                    "text-sm text-[var(--color-text-primary)]",
                    row.isMono && "font-mono text-xs",
                  )}
                >
                  {row.value}
                </span>
              )}
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Section: Risk Limits (read-only)
// ---------------------------------------------------------------------------
function RiskLimitsSection() {
  const { data: riskData, isLoading: riskLoading } = useRiskMetrics();
  const { data: ksData, isLoading: ksLoading } = useKillSwitchStatus();

  const risk = riskData as RiskMetricsData | undefined;
  const killSwitch = ksData as KillSwitchData | undefined;
  const isLoading = riskLoading || ksLoading;

  if (isLoading) {
    return (
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardContent className="p-4 space-y-3">
          <Skeleton className="h-4 w-32 bg-[var(--color-surface-2)]" />
          <Skeleton className="h-20 w-full bg-[var(--color-surface-2)]" />
        </CardContent>
      </Card>
    );
  }

  const limits = [
    {
      label: "Daily Loss Limit",
      value: formatINR(risk?.daily_loss_limit ?? 50_000),
    },
    {
      label: "Max Position Size",
      value: `${risk?.max_position_size ?? 5} qty`,
    },
    {
      label: "Max Order Value",
      value: formatINR(risk?.max_order_value ?? 100_000),
    },
    { label: "OTR Limit (SEBI)", value: "50/sec" },
  ];

  return (
    <Card
      className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
      data-testid="settings-risk"
    >
      <CardHeader className="py-3 px-4">
        <div className="flex items-center gap-2">
          <Shield className="w-4 h-4 text-[var(--color-warn)]" />
          <CardTitle className="text-sm font-medium text-[var(--color-text-primary)]">
            Risk Limits
          </CardTitle>
          <Badge variant="secondary" className="text-[10px]">
            Read-Only
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="px-4 pb-2">
        <div className="space-y-3">
          {limits.map((row) => (
            <div key={row.label} className="flex items-center justify-between">
              <span className="text-sm text-[var(--color-text-secondary)]">
                {row.label}
              </span>
              <span className="font-mono text-sm text-[var(--color-text-primary)]">
                {row.value}
              </span>
            </div>
          ))}
          <Separator className="bg-[var(--color-surface-3)]" />
          <div className="flex items-center justify-between">
            <span className="text-sm text-[var(--color-text-secondary)]">
              Kill Switch
            </span>
            <Badge
              variant={killSwitch?.active ? "destructive" : "outline"}
              className={cn(
                "text-[10px]",
                !killSwitch?.active &&
                  "border-[var(--color-profit)] text-[var(--color-profit)]",
              )}
            >
              {killSwitch?.active ? "ACTIVE" : "Inactive"}
            </Badge>
          </div>
        </div>
      </CardContent>
      <CardFooter className="px-4 py-3 border-t border-[var(--color-surface-3)]">
        <ChatCTA text="Use AI Chat to modify risk limits" />
      </CardFooter>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Section: Workspace
// ---------------------------------------------------------------------------
function WorkspaceSection() {
  const density = useUIStore((s) => s.density);
  const setDensity = useUIStore((s) => s.setDensity);

  const densityOptions: { value: Density; label: string }[] = [
    { value: "compact", label: "Compact" },
    { value: "normal", label: "Normal" },
    { value: "relaxed", label: "Relaxed" },
  ];

  return (
    <Card
      className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
      data-testid="settings-workspace"
    >
      <CardHeader className="py-3 px-4">
        <div className="flex items-center gap-2">
          <Layout className="w-4 h-4 text-[var(--color-primary)]" />
          <CardTitle className="text-sm font-medium text-[var(--color-text-primary)]">
            Workspace
          </CardTitle>
        </div>
      </CardHeader>
      <CardContent className="px-4 pb-4">
        <div className="space-y-4">
          {/* Density toggle */}
          <div>
            <span className="text-xs text-[var(--color-text-secondary)] uppercase tracking-wider">
              Display Density
            </span>
            <div
              className="flex gap-2 mt-2"
              data-testid="density-toggle"
            >
              {densityOptions.map((opt) => (
                <button
                  key={opt.value}
                  onClick={() => setDensity(opt.value)}
                  className={cn(
                    "px-3 py-1.5 rounded-md text-xs font-medium transition-all",
                    "border",
                    density === opt.value
                      ? "bg-[var(--color-primary)] text-white border-[var(--color-primary)]"
                      : "bg-[var(--color-surface-2)] text-[var(--color-text-secondary)] border-[var(--color-surface-3)] hover:border-[var(--color-primary)]/50",
                  )}
                  data-testid={`density-${opt.value}`}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          {/* Workspace presets */}
          <div>
            <span className="text-xs text-[var(--color-text-secondary)] uppercase tracking-wider">
              Keyboard Shortcuts
            </span>
            <div className="mt-2 space-y-1.5">
              {[
                { key: "Ctrl+1", label: "Trading" },
                { key: "Ctrl+2", label: "Analytics" },
                { key: "Ctrl+3", label: "Risk" },
                { key: "Ctrl+4", label: "ML Pipeline" },
                { key: "Ctrl+5", label: "Operations" },
              ].map((item) => (
                <div
                  key={item.key}
                  className="flex items-center justify-between"
                >
                  <span className="text-sm text-[var(--color-text-secondary)]">
                    {item.label}
                  </span>
                  <kbd className="px-2 py-0.5 text-xs font-mono bg-[var(--color-surface-2)] rounded border border-[var(--color-surface-3)] text-[var(--color-text-primary)]">
                    {item.key}
                  </kbd>
                </div>
              ))}
            </div>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Section: System Info
// ---------------------------------------------------------------------------
function SystemInfoSection() {
  const { data: healthData, isLoading } = useSystemHealth();
  const health = healthData as SystemHealthData | undefined;

  if (isLoading) {
    return (
      <Card className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]">
        <CardContent className="p-4 space-y-3">
          <Skeleton className="h-4 w-32 bg-[var(--color-surface-2)]" />
          <Skeleton className="h-32 w-full bg-[var(--color-surface-2)]" />
        </CardContent>
      </Card>
    );
  }

  const containers = health?.containers ?? [];
  const db = health?.database ?? { connected: false, pool_size: 0, pool_free: 0 };
  const redis = health?.redis ?? { connected: false, used_memory_mb: 0 };
  const kafka = health?.kafka ?? { connected: false, consumer_lag: 0 };
  const celery = health?.celery ?? {
    workers: 0,
    active_tasks: 0,
    queued_tasks: 0,
  };
  const overall = health?.overall ?? "unknown";

  return (
    <Card
      className="bg-[var(--color-surface-1)] border-[var(--color-surface-3)]"
      data-testid="settings-system"
    >
      <CardHeader className="py-3 px-4 flex-row items-center justify-between">
        <div className="flex items-center gap-2">
          <Server className="w-4 h-4 text-[var(--color-primary)]" />
          <CardTitle className="text-sm font-medium text-[var(--color-text-primary)]">
            System Info
          </CardTitle>
        </div>
        <Badge
          variant={overall === "healthy" ? "outline" : "destructive"}
          className={cn(
            "text-[10px]",
            overall === "healthy" &&
              "border-[var(--color-profit)] text-[var(--color-profit)]",
          )}
        >
          {overall.toUpperCase()}
        </Badge>
      </CardHeader>
      <CardContent className="px-4 pb-4 space-y-4">
        {/* Infrastructure status */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <Database className="w-3 h-3 text-[var(--color-text-muted)]" />
              <span className="text-sm text-[var(--color-text-secondary)]">
                Database (TimescaleDB)
              </span>
            </div>
            <div className="flex items-center gap-2">
              <Badge
                variant={db.connected ? "outline" : "destructive"}
                className={cn(
                  "text-[10px]",
                  db.connected &&
                    "border-[var(--color-profit)] text-[var(--color-profit)]",
                )}
              >
                {db.connected ? "Connected" : "Down"}
              </Badge>
              <span className="text-xs font-mono text-[var(--color-text-muted)]">
                Pool: {db.pool_free}/{db.pool_size}
              </span>
            </div>
          </div>

          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <HardDrive className="w-3 h-3 text-[var(--color-text-muted)]" />
              <span className="text-sm text-[var(--color-text-secondary)]">
                Redis
              </span>
            </div>
            <div className="flex items-center gap-2">
              <Badge
                variant={redis.connected ? "outline" : "destructive"}
                className={cn(
                  "text-[10px]",
                  redis.connected &&
                    "border-[var(--color-profit)] text-[var(--color-profit)]",
                )}
              >
                {redis.connected ? "Connected" : "Down"}
              </Badge>
              <span className="text-xs font-mono text-[var(--color-text-muted)]">
                {redis.used_memory_mb.toFixed(1)} MB
              </span>
            </div>
          </div>

          <div className="flex items-center justify-between">
            <div className="flex items-center gap-1.5">
              <Cpu className="w-3 h-3 text-[var(--color-text-muted)]" />
              <span className="text-sm text-[var(--color-text-secondary)]">
                Kafka
              </span>
            </div>
            <div className="flex items-center gap-2">
              <Badge
                variant={kafka.connected ? "outline" : "destructive"}
                className={cn(
                  "text-[10px]",
                  kafka.connected &&
                    "border-[var(--color-profit)] text-[var(--color-profit)]",
                )}
              >
                {kafka.connected ? "Connected" : "Down"}
              </Badge>
              <span className="text-xs font-mono text-[var(--color-text-muted)]">
                Lag: {kafka.consumer_lag}
              </span>
            </div>
          </div>
        </div>

        <Separator className="bg-[var(--color-surface-3)]" />

        {/* Celery workers */}
        <div className="space-y-2">
          <span className="text-xs text-[var(--color-text-secondary)] uppercase tracking-wider">
            Celery Workers
          </span>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <p className="text-xs text-[var(--color-text-muted)]">Workers</p>
              <p className="font-mono text-sm text-[var(--color-text-primary)]">
                {celery.workers}
              </p>
            </div>
            <div>
              <p className="text-xs text-[var(--color-text-muted)]">Active</p>
              <p className="font-mono text-sm text-[var(--color-text-primary)]">
                {celery.active_tasks}
              </p>
            </div>
            <div>
              <p className="text-xs text-[var(--color-text-muted)]">Queued</p>
              <p className="font-mono text-sm text-[var(--color-text-primary)]">
                {celery.queued_tasks}
              </p>
            </div>
          </div>
        </div>

        <Separator className="bg-[var(--color-surface-3)]" />

        {/* Connected services */}
        <div className="space-y-2">
          <span className="text-xs text-[var(--color-text-secondary)] uppercase tracking-wider">
            Services ({containers.length})
          </span>
          <div className="flex flex-wrap gap-1.5">
            {containers.map((c) => (
              <Badge
                key={c.codename}
                variant="outline"
                className={cn(
                  "text-[10px]",
                  c.status === "healthy"
                    ? "border-[var(--color-profit)] text-[var(--color-profit)]"
                    : "border-[var(--color-loss)] text-[var(--color-loss)]",
                )}
              >
                {c.codename}
                {c.port ? `:${c.port}` : ""}
              </Badge>
            ))}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Chat CTA helper
// ---------------------------------------------------------------------------
function ChatCTA({ text }: { text: string }) {
  const setChatPanelOpen = useUIStore((s) => s.setChatPanelOpen);

  return (
    <div className="flex items-center gap-2 w-full">
      <span className="text-xs text-[var(--color-text-muted)] flex-1">
        {text}
      </span>
      <Button
        variant="outline"
        size="sm"
        onClick={() => setChatPanelOpen(true)}
        data-testid="open-chat-btn"
      >
        <MessageSquare className="w-3.5 h-3.5" />
        Open Chat
      </Button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main Settings Page
// ---------------------------------------------------------------------------

export default function SettingsPage() {
  return (
    <div className="p-4 space-y-4" data-testid="page-settings">
      {/* Page header */}
      <div className="flex items-center gap-3">
        <SettingsIcon className="w-5 h-5 text-[var(--color-primary)]" />
        <div>
          <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
            Settings
          </h1>
          <p className="text-xs text-[var(--color-text-secondary)]">
            Platform configuration and system health (read-only -- use AI Chat
            to modify)
          </p>
        </div>
      </div>

      <Separator className="bg-[var(--color-surface-3)]" />

      {/* Settings grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <AccountSection />
        <RiskLimitsSection />
        <WorkspaceSection />
        <SystemInfoSection />
      </div>
    </div>
  );
}
