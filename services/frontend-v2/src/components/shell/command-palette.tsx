import { useState, useEffect } from "react";
import { useTabsStore } from "@/stores/tabs.store";
import { TabType, TAB_REGISTRY } from "@/lib/constants";
import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";

export function CommandPalette() {
  const [open, setOpen] = useState(false);
  const openTab = useTabsStore((s) => s.openTab);

  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.key === "k" && (e.ctrlKey || e.metaKey)) {
        e.preventDefault();
        setOpen((prev) => !prev);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const pages = Object.entries(TAB_REGISTRY)
    .filter(([type]) => type !== TabType.StrategyDetail)
    .map(([type, meta]) => ({ type: type as TabType, ...meta }));

  return (
    <CommandDialog open={open} onOpenChange={setOpen}>
      <CommandInput placeholder="Open a page..." />
      <CommandList>
        <CommandEmpty>No pages found.</CommandEmpty>
        <CommandGroup heading="Pages">
          {pages.map((page) => (
            <CommandItem
              key={page.type}
              onSelect={() => {
                openTab(page.type);
                setOpen(false);
              }}
            >
              {page.label}
            </CommandItem>
          ))}
        </CommandGroup>
      </CommandList>
    </CommandDialog>
  );
}
