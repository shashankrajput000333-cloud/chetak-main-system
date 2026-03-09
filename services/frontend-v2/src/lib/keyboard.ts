/** Keyboard shortcut registry — maps key combos to actions */

export interface ShortcutDef {
  key: string;
  ctrl?: boolean;
  alt?: boolean;
  shift?: boolean;
  label: string;
  action: string;
}

export const SHORTCUTS: ShortcutDef[] = [
  { key: "k", ctrl: true, label: "Command Palette", action: "command-palette" },
  { key: "w", ctrl: true, label: "Close Tab", action: "close-tab" },
  { key: "1", ctrl: true, label: "Tab 1", action: "tab-1" },
  { key: "2", ctrl: true, label: "Tab 2", action: "tab-2" },
  { key: "3", ctrl: true, label: "Tab 3", action: "tab-3" },
  { key: "4", ctrl: true, label: "Tab 4", action: "tab-4" },
  { key: "5", ctrl: true, label: "Tab 5", action: "tab-5" },
  { key: "Tab", ctrl: true, label: "Next Tab", action: "next-tab" },
];

export function formatShortcut(def: ShortcutDef): string {
  const parts: string[] = [];
  if (def.ctrl) parts.push("Ctrl");
  if (def.alt) parts.push("Alt");
  if (def.shift) parts.push("Shift");
  parts.push(def.key.length === 1 ? def.key.toUpperCase() : def.key);
  return parts.join("+");
}
