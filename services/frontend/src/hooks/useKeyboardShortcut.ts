import { useEffect } from "react";

export type KeyModifier = "ctrl" | "shift" | "alt" | "meta";

export function useKeyboardShortcut(
  key: string,
  callback: () => void,
  modifiers: KeyModifier[] = []
) {
  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      // Check if the key matches
      const keyMatches = event.key.toLowerCase() === key.toLowerCase();
      if (!keyMatches) return;

      // Check if all required modifiers are pressed
      const ctrlMatch = !modifiers.includes("ctrl") || event.ctrlKey;
      const shiftMatch = !modifiers.includes("shift") || event.shiftKey;
      const altMatch = !modifiers.includes("alt") || event.altKey;
      const metaMatch = !modifiers.includes("meta") || event.metaKey;

      // Check if any unrequired modifiers are pressed
      const noExtraCtrl = modifiers.includes("ctrl") || !event.ctrlKey;
      const noExtraShift = modifiers.includes("shift") || !event.shiftKey;
      const noExtraAlt = modifiers.includes("alt") || !event.altKey;
      const noExtraMeta = modifiers.includes("meta") || !event.metaKey;

      if (
        ctrlMatch &&
        shiftMatch &&
        altMatch &&
        metaMatch &&
        noExtraCtrl &&
        noExtraShift &&
        noExtraAlt &&
        noExtraMeta
      ) {
        event.preventDefault();
        callback();
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [key, callback, modifiers]);
}
