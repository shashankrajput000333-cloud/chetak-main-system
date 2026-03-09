import { useEffect } from "react";

type KeyCombo = { key: string; ctrl?: boolean; alt?: boolean; shift?: boolean };

export function useKeyboardShortcut(combo: KeyCombo, handler: () => void) {
  useEffect(() => {
    const listener = (e: KeyboardEvent) => {
      if (combo.ctrl && !e.ctrlKey && !e.metaKey) return;
      if (combo.alt && !e.altKey) return;
      if (combo.shift && !e.shiftKey) return;
      if (e.key.toLowerCase() !== combo.key.toLowerCase()) return;

      // Don't fire in input/textarea
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

      e.preventDefault();
      handler();
    };
    window.addEventListener("keydown", listener);
    return () => window.removeEventListener("keydown", listener);
  }, [combo.key, combo.ctrl, combo.alt, combo.shift, handler]);
}
