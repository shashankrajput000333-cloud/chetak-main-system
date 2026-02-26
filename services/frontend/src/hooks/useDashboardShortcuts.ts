/**
 * Dashboard-level keyboard shortcuts.
 * Ctrl+1–4: Switch workspace presets
 * Ctrl+Shift+D: Toggle density
 * Escape: Deselect linked symbol
 */
import { useEffect, useCallback } from "react";
import { useUIStore } from "@/stores/uiStore";

const DENSITY_CYCLE: Array<"compact" | "normal" | "relaxed"> = ["compact", "normal", "relaxed"];

const WORKSPACE_PRESETS = ["default", "trading", "analytics", "compact"];

export function useDashboardShortcuts(
  onWorkspaceChange?: (name: string) => void,
) {
  const setDensity = useUIStore((s) => s.setDensity);
  const density = useUIStore((s) => s.density);
  const setLinkedSymbol = useUIStore((s) => s.setLinkedSymbol);

  const handleKeyDown = useCallback(
    (e: KeyboardEvent) => {
      // Ignore shortcuts when typing in inputs
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

      // Ctrl+1–4: Switch workspace
      if (e.ctrlKey && !e.shiftKey && !e.altKey) {
        const num = parseInt(e.key, 10);
        if (num >= 1 && num <= 4) {
          e.preventDefault();
          onWorkspaceChange?.(WORKSPACE_PRESETS[num - 1]);
          return;
        }
      }

      // Ctrl+Shift+D: Toggle density
      if (e.ctrlKey && e.shiftKey && e.key.toLowerCase() === "d") {
        e.preventDefault();
        const idx = DENSITY_CYCLE.indexOf(density);
        const next = DENSITY_CYCLE[(idx + 1) % DENSITY_CYCLE.length];
        setDensity(next);
        return;
      }

      // Escape: Deselect linked symbol
      if (e.key === "Escape" && !e.ctrlKey && !e.shiftKey && !e.altKey) {
        setLinkedSymbol(null);
      }
    },
    [density, setDensity, setLinkedSymbol, onWorkspaceChange],
  );

  useEffect(() => {
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [handleKeyDown]);
}
