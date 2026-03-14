import { useState, useEffect, useCallback } from "react";
import { useNavigate } from "react-router-dom";

interface StrategyItem {
  id: string;
}

interface UseStrategyKeyboardNavResult {
  selectedIndex: number;
  setSelectedIndex: (i: number) => void;
}

/**
 * E3: Keyboard navigation for strategy card lists.
 * j = next, k = previous, Enter = navigate to detail, Escape = clear selection.
 * Ignores keystrokes when focus is inside INPUT/TEXTAREA/SELECT elements.
 */
export function useStrategyKeyboardNav(
  strategies: StrategyItem[],
): UseStrategyKeyboardNavResult {
  const [selectedIndex, setSelectedIndex] = useState(-1);
  const navigate = useNavigate();

  const handleKeyDown = useCallback(
    (e: KeyboardEvent) => {
      // Guard: ignore when typing in form elements
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;

      switch (e.key) {
        case "j":
          e.preventDefault();
          setSelectedIndex((prev) =>
            prev < strategies.length - 1 ? prev + 1 : 0,
          );
          break;
        case "k":
          e.preventDefault();
          setSelectedIndex((prev) =>
            prev > 0 ? prev - 1 : strategies.length - 1,
          );
          break;
        case "Enter":
          setSelectedIndex((prev) => {
            if (prev >= 0 && prev < strategies.length) {
              e.preventDefault();
              navigate(`/strategies/${strategies[prev].id}`);
            }
            return prev;
          });
          break;
        case "Escape":
          e.preventDefault();
          setSelectedIndex(-1);
          break;
      }
    },
    [strategies, navigate],
  );

  useEffect(() => {
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [handleKeyDown]);

  return { selectedIndex, setSelectedIndex };
}
