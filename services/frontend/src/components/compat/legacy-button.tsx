/**
 * Backward-compatible Button wrapper.
 * Maps old API (loading, variant="primary"/"danger") to shadcn Button.
 * Will be removed when all pages are rewritten in Phase 2-3.
 */
import { type ComponentProps } from "react";
import { Button as ShadcnButton } from "@/components/ui/button";
import { Loader2 } from "lucide-react";

type ShadcnVariant = ComponentProps<typeof ShadcnButton>["variant"];

const VARIANT_MAP: Record<string, ShadcnVariant> = {
  primary: "default",
  danger: "destructive",
  secondary: "secondary",
  ghost: "ghost",
  default: "default",
  destructive: "destructive",
  outline: "outline",
  link: "link",
};

interface LegacyButtonProps extends Omit<ComponentProps<typeof ShadcnButton>, "variant"> {
  variant?: string;
  loading?: boolean;
}

export function LegacyButton({
  variant = "primary",
  loading = false,
  disabled,
  children,
  ...props
}: LegacyButtonProps) {
  const mapped = VARIANT_MAP[variant] ?? "default";
  return (
    <ShadcnButton
      variant={mapped}
      disabled={disabled || loading}
      {...props}
    >
      {loading && <Loader2 className="size-4 animate-spin" />}
      {children}
    </ShadcnButton>
  );
}
