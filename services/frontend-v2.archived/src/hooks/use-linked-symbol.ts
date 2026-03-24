import { useUIStore } from "@/stores/ui.store";

export function useLinkedSymbol() {
  const linkedSymbol = useUIStore((s) => s.linkedSymbol);
  const setLinkedSymbol = useUIStore((s) => s.setLinkedSymbol);
  return { linkedSymbol, setLinkedSymbol };
}
