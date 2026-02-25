/**
 * Backward-compatible Select wrapper.
 * Maps old API (options, value, onChange, label) to shadcn Select.
 * Will be removed when all pages are rewritten in Phase 2-3.
 */
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";

interface SelectOption {
  value: string;
  label: string;
}

interface LegacySelectProps {
  options: SelectOption[];
  value: string;
  onChange: (e: { target: { value: string } }) => void;
  label?: string;
  error?: string;
  placeholder?: string;
  className?: string;
}

export function LegacySelect({
  options,
  value,
  onChange,
  label,
  error,
  placeholder,
}: LegacySelectProps) {
  return (
    <div className="space-y-1.5">
      {label && <Label>{label}</Label>}
      <Select
        value={value}
        onValueChange={(v) => onChange({ target: { value: v } })}
      >
        <SelectTrigger>
          <SelectValue placeholder={placeholder ?? "Select..."} />
        </SelectTrigger>
        <SelectContent>
          {options.map((opt) => (
            <SelectItem key={opt.value} value={opt.value}>
              {opt.label}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
      {error && <p className="text-xs text-destructive">{error}</p>}
    </div>
  );
}
