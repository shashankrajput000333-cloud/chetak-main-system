/**
 * E5: TWRR Toggle — tab toggle for equity curve view modes.
 * Glass Cockpit pattern: read-only display with 3 return methodologies:
 *   - Simple: raw P&L / initial capital
 *   - TWRR: Time-Weighted Rate of Return (geometric linking)
 *   - MWRR: Money-Weighted Rate of Return (IRR-based)
 */
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { cn } from "@/lib/utils";

export type ReturnMode = "simple" | "twrr" | "mwrr";

export interface ReturnModeData {
  value: number;
  annualized: number;
  periods: number;
  label: string;
}

interface TwrrToggleProps {
  mode: ReturnMode;
  onModeChange: (mode: ReturnMode) => void;
  data: Record<ReturnMode, ReturnModeData>;
  className?: string;
}

function returnColor(value: number): string {
  if (value > 0) return "text-profit";
  if (value < 0) return "text-loss";
  return "text-foreground";
}

function ModeDisplay({ mode }: { mode: ReturnModeData }) {
  return (
    <div className="space-y-3 pt-2">
      <div className="flex items-center justify-between">
        <span className="text-xs text-muted-foreground">Cumulative Return</span>
        <span
          className={cn(
            "font-mono text-lg font-bold tabular-nums",
            returnColor(mode.value),
          )}
        >
          {mode.value >= 0 ? "+" : ""}
          {(mode.value * 100).toFixed(2)}%
        </span>
      </div>
      <div className="flex items-center justify-between">
        <span className="text-xs text-muted-foreground">Annualized</span>
        <span
          className={cn(
            "font-mono text-sm font-medium tabular-nums",
            returnColor(mode.annualized),
          )}
        >
          {mode.annualized >= 0 ? "+" : ""}
          {(mode.annualized * 100).toFixed(2)}%
        </span>
      </div>
      <div className="flex items-center justify-between">
        <span className="text-xs text-muted-foreground">Periods</span>
        <span className="font-mono text-sm tabular-nums text-foreground">
          {mode.periods}
        </span>
      </div>
      <p className="text-[11px] text-muted-foreground leading-relaxed">
        {mode.label}
      </p>
    </div>
  );
}

export function TwrrToggle({ mode, onModeChange, data, className }: TwrrToggleProps) {
  return (
    <Card className={cn("h-full flex flex-col", className)} data-testid="twrr-toggle">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-muted-foreground">
          Return Methodology
        </CardTitle>
      </CardHeader>

      <CardContent className="flex-1">
        <Tabs value={mode} onValueChange={(v) => onModeChange(v as ReturnMode)}>
          <TabsList className="w-full">
            <TabsTrigger value="simple" className="flex-1 text-xs">
              Simple
            </TabsTrigger>
            <TabsTrigger value="twrr" className="flex-1 text-xs">
              TWRR
            </TabsTrigger>
            <TabsTrigger value="mwrr" className="flex-1 text-xs">
              MWRR
            </TabsTrigger>
          </TabsList>

          <TabsContent value="simple">
            <ModeDisplay mode={data.simple} />
          </TabsContent>
          <TabsContent value="twrr">
            <ModeDisplay mode={data.twrr} />
          </TabsContent>
          <TabsContent value="mwrr">
            <ModeDisplay mode={data.mwrr} />
          </TabsContent>
        </Tabs>
      </CardContent>
    </Card>
  );
}
