/**
 * Density Toggle — switches between compact/normal/relaxed information density.
 */
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Rows3, Rows4, AlignJustify } from "lucide-react";
import { useUIStore, type Density } from "@/stores/uiStore";

const DENSITY_OPTIONS: { value: Density; icon: typeof Rows3; label: string }[] = [
  { value: "compact", icon: Rows4, label: "Compact" },
  { value: "normal", icon: Rows3, label: "Normal" },
  { value: "relaxed", icon: AlignJustify, label: "Relaxed" },
];

export function DensityToggle() {
  const density = useUIStore((s) => s.density);
  const setDensity = useUIStore((s) => s.setDensity);

  return (
    <ToggleGroup
      type="single"
      value={density}
      onValueChange={(v) => v && setDensity(v as Density)}
      className="gap-0"
    >
      {DENSITY_OPTIONS.map(({ value, icon: Icon, label }) => (
        <ToggleGroupItem
          key={value}
          value={value}
          size="sm"
          className="h-7 w-7"
          title={label}
        >
          <Icon className="h-3.5 w-3.5" />
        </ToggleGroupItem>
      ))}
    </ToggleGroup>
  );
}
