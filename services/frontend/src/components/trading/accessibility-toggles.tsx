import { Switch } from "@/components/ui/switch";
import { Label } from "@/components/ui/label";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { cn } from "@/lib/utils";
import { useUIStore, type Density } from "@/stores/uiStore";

interface AccessibilityTogglesProps {
  className?: string;
}

/**
 * E14/E16: Accessibility settings panel.
 * - Color-blind mode toggle
 * - Reduced motion toggle
 * - Density selector (compact / normal / relaxed)
 */
export function AccessibilityToggles({ className }: AccessibilityTogglesProps) {
  const colorBlind = useUIStore((s) => s.colorBlind);
  const reducedMotion = useUIStore((s) => s.reducedMotion);
  const density = useUIStore((s) => s.density);
  const setColorBlind = useUIStore((s) => s.setColorBlind);
  const setReducedMotion = useUIStore((s) => s.setReducedMotion);
  const setDensity = useUIStore((s) => s.setDensity);

  return (
    <div
      data-testid="accessibility-toggles"
      className={cn(
        "flex flex-col gap-4 rounded-lg border border-border bg-card p-4",
        className,
      )}
    >
      <h3 className="text-sm font-semibold text-foreground">Accessibility</h3>

      {/* Color-blind mode */}
      <div className="flex items-center justify-between gap-3">
        <Label htmlFor="colorblind-toggle" className="text-sm text-muted-foreground">
          Color-blind mode
        </Label>
        <Switch
          id="colorblind-toggle"
          checked={colorBlind}
          onCheckedChange={setColorBlind}
        />
      </div>

      {/* Reduced motion */}
      <div className="flex items-center justify-between gap-3">
        <Label htmlFor="motion-toggle" className="text-sm text-muted-foreground">
          Reduced motion
        </Label>
        <Switch
          id="motion-toggle"
          checked={reducedMotion}
          onCheckedChange={setReducedMotion}
        />
      </div>

      {/* Density selector */}
      <div className="flex flex-col gap-2">
        <Label className="text-sm text-muted-foreground">Density</Label>
        <ToggleGroup
          type="single"
          value={density}
          onValueChange={(val) => {
            if (val) setDensity(val as Density);
          }}
          variant="outline"
          size="sm"
        >
          <ToggleGroupItem value="compact" aria-label="Compact density">
            Compact
          </ToggleGroupItem>
          <ToggleGroupItem value="normal" aria-label="Normal density">
            Normal
          </ToggleGroupItem>
          <ToggleGroupItem value="relaxed" aria-label="Relaxed density">
            Relaxed
          </ToggleGroupItem>
        </ToggleGroup>
      </div>
    </div>
  );
}
