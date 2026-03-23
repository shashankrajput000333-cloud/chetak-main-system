/**
 * Signal Reasoning Panel — shows why a trading signal was generated.
 * "Glass Box" AI transparency pattern.
 */
import {
  Accordion,
  AccordionContent,
  AccordionItem,
  AccordionTrigger,
} from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/progress";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { cn } from "@/lib/utils";
import { formatISTTime } from "@/lib/formatters";

export interface SignalData {
  id: string;
  symbol: string;
  direction: "BUY" | "SELL";
  confidence: number;
  timestamp: number;
  strategy: string;
  acted: boolean;
  indicators?: { name: string; value: number; weight: number }[];
  regime?: string;
  anomalyScore?: number;
  mlPenalty?: number;
}

interface SignalReasoningProps {
  signal: SignalData;
  defaultOpen?: boolean;
}

function confidenceColor(c: number): string {
  if (c >= 0.7) return "text-profit";
  if (c >= 0.4) return "text-warn";
  return "text-loss";
}

function confidenceProgressColor(c: number): string {
  if (c >= 0.7) return "[&>div]:bg-profit";
  if (c >= 0.4) return "[&>div]:bg-warn";
  return "[&>div]:bg-loss";
}

export function SignalReasoning({ signal, defaultOpen }: SignalReasoningProps) {
  return (
    <Accordion type="single" collapsible defaultValue={defaultOpen ? signal.id : undefined}>
      <AccordionItem value={signal.id} className="border-border/40">
        <AccordionTrigger className="py-2 px-3 hover:no-underline">
          <div className="flex items-center gap-2 text-left">
            <Badge
              variant={signal.direction === "BUY" ? "default" : "destructive"}
              className="text-[10px] px-1.5"
            >
              {signal.direction}
            </Badge>
            <span className="font-medium text-sm">{signal.symbol}</span>
            <div className="flex items-center gap-1.5 ml-auto">
              <Progress
                value={signal.confidence * 100}
                className={cn("h-1.5 w-16", confidenceProgressColor(signal.confidence))}
              />
              <span className={cn("font-mono text-xs tabular-nums", confidenceColor(signal.confidence))}>
                {(signal.confidence * 100).toFixed(0)}%
              </span>
            </div>
            <Badge
              variant={signal.acted ? "default" : "secondary"}
              className="text-[9px] px-1"
            >
              {signal.acted ? "Acted" : "Skipped"}
            </Badge>
            <span className="font-mono text-[10px] text-muted-foreground">
              {formatISTTime(signal.timestamp)}
            </span>
          </div>
        </AccordionTrigger>
        <AccordionContent className="px-3 pb-3">
          <div className="space-y-3">
            {/* Strategy + Regime */}
            <div className="flex items-center gap-2">
              <span className="text-xs text-muted-foreground">Strategy:</span>
              <Badge variant="outline" className="text-[10px]">
                {signal.strategy}
              </Badge>
              {signal.regime && (
                <>
                  <span className="text-xs text-muted-foreground ml-2">Regime:</span>
                  <Badge variant="outline" className="text-[10px]">
                    {signal.regime}
                  </Badge>
                </>
              )}
            </div>

            {/* Indicator table */}
            {signal.indicators && signal.indicators.length > 0 && (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead className="text-xs h-7">Indicator</TableHead>
                    <TableHead className="text-xs text-right h-7">Value</TableHead>
                    <TableHead className="text-xs text-right h-7">Weight</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {signal.indicators.map((ind) => (
                    <TableRow key={ind.name}>
                      <TableCell className="text-xs py-1">{ind.name}</TableCell>
                      <TableCell className="text-right font-mono text-xs py-1">
                        {ind.value.toFixed(2)}
                      </TableCell>
                      <TableCell className="text-right font-mono text-xs py-1">
                        {(ind.weight * 100).toFixed(0)}%
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}

            {/* ML scores */}
            <div className="flex items-center gap-4 text-xs">
              {signal.anomalyScore != null && (
                <div>
                  <span className="text-muted-foreground">Anomaly: </span>
                  <span className={cn(
                    "font-mono",
                    signal.anomalyScore > 4.5 ? "text-loss" : "text-foreground",
                  )}>
                    {signal.anomalyScore.toFixed(2)}
                  </span>
                </div>
              )}
              {signal.mlPenalty != null && (
                <div>
                  <span className="text-muted-foreground">ML Penalty: </span>
                  <span className={cn(
                    "font-mono",
                    signal.mlPenalty < 0.5 ? "text-loss" : "text-foreground",
                  )}>
                    {signal.mlPenalty.toFixed(2)}
                  </span>
                </div>
              )}
            </div>
          </div>
        </AccordionContent>
      </AccordionItem>
    </Accordion>
  );
}
