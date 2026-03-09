import { useMemo } from "react";
import { useUIStore } from "@/stores/ui.store";

export function useAgGridTheme() {
  const density = useUIStore((s) => s.density);

  return useMemo(() => {
    const rowHeight = density === "compact" ? 28 : density === "relaxed" ? 44 : 36;
    const headerHeight = density === "compact" ? 32 : density === "relaxed" ? 48 : 40;
    const fontSize = density === "compact" ? 13 : density === "relaxed" ? 15 : 14;

    return {
      rowHeight,
      headerHeight,
      fontSize,
      domLayout: "autoHeight" as const,
    };
  }, [density]);
}
