import { CheckCircle2, XCircle, AlertTriangle, Shield } from "lucide-react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export interface SebiComplianceData {
  algoIdCompliant: boolean;
  otrStatus: "ok" | "warning" | "critical";
  otrValue: number;
  killSwitchReady: boolean;
  dailyLossStatus: string;
  dailyLossPct: number;
}

function trafficLight(data: SebiComplianceData): "green" | "yellow" | "red" {
  const hasCritical =
    !data.algoIdCompliant ||
    data.otrStatus === "critical" ||
    !data.killSwitchReady ||
    data.dailyLossStatus === "critical";
  if (hasCritical) return "red";

  const hasWarning =
    data.otrStatus === "warning" || data.dailyLossStatus === "warning";
  if (hasWarning) return "yellow";

  return "green";
}

const lightColors = {
  green: "bg-profit text-profit",
  yellow: "bg-warn text-warn",
  red: "bg-loss text-loss",
} as const;

const lightLabels = {
  green: "All Clear",
  yellow: "Warning",
  red: "Critical",
} as const;

function CheckRow({
  label,
  ok,
  detail,
}: {
  label: string;
  ok: boolean;
  detail?: string;
}) {
  return (
    <div className="flex items-center justify-between py-1.5">
      <div className="flex items-center gap-2 text-sm">
        {ok ? (
          <CheckCircle2 className="h-4 w-4 text-profit" />
        ) : (
          <XCircle className="h-4 w-4 text-loss" />
        )}
        <span>{label}</span>
      </div>
      {detail && (
        <span className="font-mono-price text-xs text-muted-foreground">
          {detail}
        </span>
      )}
    </div>
  );
}

export default function SebiCompliance({ data }: { data: SebiComplianceData }) {
  const light = trafficLight(data);

  return (
    <Card data-testid="sebi-compliance">
      <CardHeader>
        <CardTitle className="flex items-center gap-2 text-sm font-medium">
          <Shield className="h-4 w-4" /> Compliance Status
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-3">
        {/* Traffic light indicator */}
        <div className="flex items-center gap-3">
          <div className="flex gap-1.5">
            <div
              className={cn(
                "h-4 w-4 rounded-full",
                light === "red" ? "bg-loss" : "bg-loss/20",
              )}
            />
            <div
              className={cn(
                "h-4 w-4 rounded-full",
                light === "yellow" ? "bg-warn" : "bg-warn/20",
              )}
            />
            <div
              className={cn(
                "h-4 w-4 rounded-full",
                light === "green" ? "bg-profit" : "bg-profit/20",
              )}
            />
          </div>
          <span
            className={cn("text-sm font-semibold", lightColors[light])}
            data-testid="compliance-light"
          >
            {lightLabels[light]}
          </span>
        </div>

        {/* Individual checks */}
        <div className="divide-y divide-border/40">
          <CheckRow
            label="Algo ID on all orders"
            ok={data.algoIdCompliant}
          />
          <CheckRow
            label="OTR < 50"
            ok={data.otrStatus !== "critical"}
            detail={`Current: ${data.otrValue.toFixed(1)}`}
          />
          <CheckRow label="Kill switch ready" ok={data.killSwitchReady} />
          <CheckRow
            label="Daily loss within limit"
            ok={data.dailyLossStatus !== "critical"}
            detail={`${data.dailyLossPct.toFixed(1)}%`}
          />
        </div>

        {/* Warning banner when not all green */}
        {light !== "green" && (
          <div
            className={cn(
              "flex items-center gap-2 rounded-lg px-3 py-2 text-xs",
              light === "red"
                ? "bg-loss/10 text-loss"
                : "bg-warn/10 text-warn",
            )}
          >
            <AlertTriangle className="h-3.5 w-3.5" />
            {light === "red"
              ? "Critical compliance issue detected. Trading may be halted."
              : "Warning: review flagged items before market open."}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
