import {
  Settings,
  Monitor,
  Keyboard,
  Info,
  Check,
  ExternalLink,
} from "lucide-react";
import { useUIStore } from "@/stores/ui.store";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import type { Density } from "@/types/ui";

const DENSITY_OPTIONS: { value: Density; label: string; description: string }[] = [
  { value: "compact", label: "Compact", description: "Tighter spacing, more data visible" },
  { value: "normal", label: "Normal", description: "Balanced spacing for everyday use" },
  { value: "relaxed", label: "Relaxed", description: "More breathing room between elements" },
];

const SHORTCUTS: { keys: string; description: string }[] = [
  { keys: "Ctrl + 1", description: "Switch to tab 1" },
  { keys: "Ctrl + 2", description: "Switch to tab 2" },
  { keys: "Ctrl + 3", description: "Switch to tab 3" },
  { keys: "Ctrl + 4", description: "Switch to tab 4" },
  { keys: "Ctrl + 5", description: "Switch to tab 5" },
  { keys: "Ctrl + W", description: "Close current tab" },
  { keys: "Ctrl + K", description: "Open command palette" },
];

export default function SettingsPage() {
  const density = useUIStore((s) => s.density);
  const setDensity = useUIStore((s) => s.setDensity);

  return (
    <div className="p-4 space-y-4 max-w-3xl">
      {/* Header */}
      <div className="flex items-center gap-3">
        <Settings size={20} className="text-[var(--color-text-muted)]" />
        <h1 className="text-lg font-semibold text-[var(--color-text-primary)]">
          Settings
        </h1>
      </div>

      {/* Appearance */}
      <Card>
        <CardHeader className="py-3">
          <div className="flex items-center gap-2">
            <Monitor size={16} className="text-[var(--color-text-muted)]" />
            <CardTitle className="text-sm font-medium">Appearance</CardTitle>
          </div>
          <CardDescription>
            Adjust display density to control how much information is shown on screen.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="text-xs font-medium uppercase tracking-wider text-[var(--color-text-muted)]">
            Display Density
          </div>
          <div className="grid gap-2">
            {DENSITY_OPTIONS.map((option) => (
              <button
                key={option.value}
                onClick={() => setDensity(option.value)}
                className={`
                  flex items-center justify-between rounded-lg border px-4 py-3 text-left transition-colors
                  ${
                    density === option.value
                      ? "border-[var(--color-primary)] bg-[var(--color-surface-2)]"
                      : "border-[var(--color-surface-3)] bg-[var(--color-surface-1)] hover:bg-[var(--color-surface-2)]"
                  }
                `}
              >
                <div>
                  <div className="text-sm font-medium text-[var(--color-text-primary)]">
                    {option.label}
                  </div>
                  <div className="text-xs text-[var(--color-text-muted)]">
                    {option.description}
                  </div>
                </div>
                {density === option.value && (
                  <Check size={16} className="text-[var(--color-primary)] shrink-0" />
                )}
              </button>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* Keyboard Shortcuts */}
      <Card>
        <CardHeader className="py-3">
          <div className="flex items-center gap-2">
            <Keyboard size={16} className="text-[var(--color-text-muted)]" />
            <CardTitle className="text-sm font-medium">Keyboard Shortcuts</CardTitle>
          </div>
          <CardDescription>
            Keyboard shortcuts for faster navigation.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="space-y-0">
            {SHORTCUTS.map((shortcut, index) => (
              <div key={shortcut.keys}>
                <div className="flex items-center justify-between py-2">
                  <span className="text-sm text-[var(--color-text-secondary)]">
                    {shortcut.description}
                  </span>
                  <Badge variant="outline" className="font-mono text-xs">
                    {shortcut.keys}
                  </Badge>
                </div>
                {index < SHORTCUTS.length - 1 && <Separator />}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      {/* About */}
      <Card>
        <CardHeader className="py-3">
          <div className="flex items-center gap-2">
            <Info size={16} className="text-[var(--color-text-muted)]" />
            <CardTitle className="text-sm font-medium">About</CardTitle>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="grid gap-3">
            <div className="flex items-center justify-between">
              <span className="text-sm text-[var(--color-text-secondary)]">Application</span>
              <span className="text-sm font-medium text-[var(--color-text-primary)]">
                Chetak Trading Platform
              </span>
            </div>
            <Separator />
            <div className="flex items-center justify-between">
              <span className="text-sm text-[var(--color-text-secondary)]">Version</span>
              <Badge variant="secondary" className="font-mono text-xs">v2.0.0</Badge>
            </div>
            <Separator />
            <div className="flex items-center justify-between">
              <span className="text-sm text-[var(--color-text-secondary)]">Architecture</span>
              <span className="text-sm text-[var(--color-text-primary)]">QCLAW</span>
            </div>
            <Separator />
            <div className="flex items-center justify-between">
              <span className="text-sm text-[var(--color-text-secondary)]">Documentation</span>
              <a
                href="https://github.com/shashankrajput000333-cloud/chetak-main-system"
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-sm text-[var(--color-primary)] hover:underline"
              >
                GitHub
                <ExternalLink size={12} />
              </a>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}