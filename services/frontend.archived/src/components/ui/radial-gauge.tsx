/**
 * RadialGauge — SVG radial gauge with animated arc fill.
 * Custom component for VaR/OTR on Risk page.
 * Supports configurable color zones.
 */
import { cn } from "@/lib/utils";

interface GaugeZone {
  /** Upper bound of this zone as fraction [0, 1] */
  upTo: number;
  /** CSS color */
  color: string;
}

interface RadialGaugeProps {
  /** Current value */
  value: number;
  /** Maximum value (gauge shows value/max as percentage) */
  max: number;
  /** Label below the value */
  label: string;
  /** Size in px (default 140) */
  size?: number;
  /** Stroke width (default 10) */
  strokeWidth?: number;
  /** Color zones (default: emerald/amber/red thirds) */
  zones?: GaugeZone[];
  /** Unit suffix displayed after the value (default "") */
  unit?: string;
  className?: string;
  /** Number of decimal places (default 1) */
  decimalPlaces?: number;
}

const DEFAULT_ZONES: GaugeZone[] = [
  { upTo: 0.33, color: "var(--color-profit)" },
  { upTo: 0.66, color: "var(--color-warn)" },
  { upTo: 1.0, color: "var(--color-loss)" },
];

function getZoneColor(fraction: number, zones: GaugeZone[]): string {
  for (const zone of zones) {
    if (fraction <= zone.upTo) return zone.color;
  }
  return zones[zones.length - 1]?.color ?? "var(--color-loss)";
}

export function RadialGauge({
  value,
  max,
  label,
  size = 140,
  strokeWidth = 10,
  zones = DEFAULT_ZONES,
  unit = "",
  className,
  decimalPlaces = 1,
}: RadialGaugeProps) {
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const fraction = max > 0 ? Math.min(value / max, 1) : 0;
  // We draw a 270° arc (not full circle)
  const arcLength = circumference * 0.75;
  const filledLength = arcLength * fraction;
  const emptyLength = arcLength - filledLength;
  const arcColor = getZoneColor(fraction, zones);

  return (
    <div className={cn("flex flex-col items-center", className)}>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        className="-rotate-[135deg]"
      >
        {/* Track arc */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          className="gauge-track"
          strokeWidth={strokeWidth}
          strokeDasharray={`${arcLength} ${circumference}`}
        />
        {/* Filled arc */}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          className="gauge-arc"
          stroke={arcColor}
          strokeWidth={strokeWidth}
          strokeDasharray={`${filledLength} ${circumference - filledLength + emptyLength}`}
        />
      </svg>
      {/* Center text overlay */}
      <div
        className="flex flex-col items-center justify-center"
        style={{ marginTop: -(size * 0.55) }}
      >
        <span className="text-2xl font-bold font-mono-price tabular-nums">
          {value.toFixed(decimalPlaces)}{unit}
        </span>
        <span className="text-xs text-muted-foreground mt-0.5">{label}</span>
      </div>
      {/* Spacer to reserve the bottom area */}
      <div style={{ height: size * 0.2 }} />
    </div>
  );
}
