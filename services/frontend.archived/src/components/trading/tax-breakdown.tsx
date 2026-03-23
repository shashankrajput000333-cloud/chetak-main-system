/**
 * STT/GST P&L Tax Breakdown — Indian regulatory charges calculator.
 * Frontend-only computation from hardcoded SEBI rates (2026).
 */
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { formatINRDecimal } from "@/lib/formatters";
import { cn } from "@/lib/utils";

interface TaxBreakdownProps {
  /** Gross turnover (buy + sell value) */
  turnover: number;
  /** Gross P&L before charges */
  grossPnl: number;
  /** Whether positions are intraday */
  isIntraday?: boolean;
  className?: string;
}

// 2026 SEBI/NSE rates for equity intraday
const RATES = {
  stt_intraday: 0.025 / 100, // 0.025% on sell side
  stt_delivery: 0.1 / 100, // 0.1% on both sides
  exchange_txn: 0.00345 / 100, // NSE transaction charge
  gst: 18 / 100, // GST on brokerage + exchange charges
  sebi_turnover: 0.0001 / 100, // SEBI turnover fee
  stamp_duty: 0.003 / 100, // Stamp duty (buy side)
};

export function TaxBreakdown({
  turnover,
  grossPnl,
  isIntraday = true,
  className,
}: TaxBreakdownProps) {
  const sellSide = turnover / 2;
  const buySide = turnover / 2;

  const stt = isIntraday
    ? sellSide * RATES.stt_intraday
    : turnover * RATES.stt_delivery;
  const exchangeCharge = turnover * RATES.exchange_txn;
  const sebiCharge = turnover * RATES.sebi_turnover;
  const stampDuty = buySide * RATES.stamp_duty;
  const gst = (exchangeCharge) * RATES.gst; // GST on exchange charges
  const totalCharges = stt + exchangeCharge + sebiCharge + stampDuty + gst;
  const netPnl = grossPnl - totalCharges;

  const charges = [
    { label: "STT", value: stt },
    { label: "Exchange Txn", value: exchangeCharge },
    { label: "GST (18%)", value: gst },
    { label: "SEBI Charges", value: sebiCharge },
    { label: "Stamp Duty", value: stampDuty },
  ];

  return (
    <Card className={cn("h-full", className)}>
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Charges Breakdown
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {charges.map(({ label, value }) => (
          <div key={label} className="flex items-center justify-between text-xs">
            <span className="text-muted-foreground">{label}</span>
            <span className="font-mono text-loss">{formatINRDecimal(value)}</span>
          </div>
        ))}
        <Separator />
        <div className="flex items-center justify-between text-xs">
          <span className="text-muted-foreground font-medium">Total Charges</span>
          <span className="font-mono font-semibold text-loss">
            {formatINRDecimal(totalCharges)}
          </span>
        </div>
        <div className="flex items-center justify-between text-sm">
          <span className="font-medium">Net P&L</span>
          <span
            className={cn(
              "font-mono font-bold tabular-nums",
              netPnl >= 0 ? "text-profit" : "text-loss",
            )}
          >
            {netPnl >= 0 ? "+" : ""}
            {formatINRDecimal(netPnl)}
          </span>
        </div>
      </CardContent>
    </Card>
  );
}
