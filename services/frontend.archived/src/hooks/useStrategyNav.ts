import { useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";

/**
 * Keyboard navigation for Strategy Monitor (E3).
 * j = next strategy, k = previous, Enter = drill into selected, Esc = deselect.
 */
export function useStrategyNav(strategyIds: string[]) {
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const navigate = useNavigate();

  const selectedId = selectedIndex >= 0 && selectedIndex < strategyIds.length
    ? strategyIds[selectedIndex]
    : null;

  const handleKeyDown = useCallback(
    (e: KeyboardEvent) => {
      // Don't intercept when typing in inputs
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

      switch (e.key) {
        case "j":
          e.preventDefault();
          setSelectedIndex((prev) =>
            prev < strategyIds.length - 1 ? prev + 1 : 0,
          );
          break;
        case "k":
          e.preventDefault();
          setSelectedIndex((prev) =>
            prev > 0 ? prev - 1 : strategyIds.length - 1,
          );
          break;
        case "Enter":
          if (selectedId) {
            e.preventDefault();
            navigate(`/strategies/${selectedId}`);
          }
          break;
        case "Escape":
          e.preventDefault();
          setSelectedIndex(-1);
          break;
      }
    },
    [strategyIds, selectedId, navigate],
  );

  useEffect(() => {
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [handleKeyDown]);

  return { selectedIndex, selectedId };
}
