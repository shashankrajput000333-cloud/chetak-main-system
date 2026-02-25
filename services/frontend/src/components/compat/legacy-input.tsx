/**
 * Backward-compatible Input wrapper.
 * Maps old API (label, error, icon) to shadcn Input + Label.
 * Will be removed when all pages are rewritten in Phase 2-3.
 */
import { type ComponentProps } from "react";
import { Input as ShadcnInput } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { cn } from "@/lib/utils";
import type { LucideIcon } from "lucide-react";

interface LegacyInputProps extends ComponentProps<typeof ShadcnInput> {
  label?: string;
  error?: string;
  icon?: LucideIcon;
}

export function LegacyInput({
  label,
  error,
  icon: Icon,
  id,
  className,
  ...props
}: LegacyInputProps) {
  const inputId = id ?? (label ? label.toLowerCase().replace(/\s+/g, "-") : undefined);
  return (
    <div className="space-y-1.5">
      {label && <Label htmlFor={inputId}>{label}</Label>}
      <div className="relative">
        {Icon && (
          <Icon className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
        )}
        <ShadcnInput
          id={inputId}
          className={cn(Icon && "pl-9", error && "border-destructive", className)}
          {...props}
        />
      </div>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
