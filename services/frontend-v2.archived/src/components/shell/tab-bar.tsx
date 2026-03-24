import { useTabsStore } from "@/stores/tabs.store";
import { TabType, TAB_REGISTRY } from "@/lib/constants";
import { cn } from "@/lib/utils";
import { X, Plus } from "lucide-react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";

export function TabBar() {
  const tabs = useTabsStore((s) => s.tabs);
  const activeTabId = useTabsStore((s) => s.activeTabId);
  const setActiveTab = useTabsStore((s) => s.setActiveTab);
  const closeTab = useTabsStore((s) => s.closeTab);
  const openTab = useTabsStore((s) => s.openTab);

  const availableTabs = Object.entries(TAB_REGISTRY)
    .filter(([type]) => !tabs.some((t) => t.type === type) && type !== TabType.StrategyDetail)
    .map(([type, meta]) => ({ type: type as TabType, ...meta }));

  return (
    <div className="flex items-center bg-[var(--color-surface-1)] border-b border-[var(--color-border)] h-9 overflow-x-auto">
      <div className="flex items-center min-w-0 flex-1">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={cn(
              "flex items-center gap-1.5 px-3 h-9 text-sm whitespace-nowrap border-r border-[var(--color-border)] transition-colors",
              "hover:bg-[var(--color-surface-3)]",
              activeTabId === tab.id
                ? "bg-[var(--color-background)] text-[var(--color-text-primary)] border-b-2 border-b-[var(--color-primary)]"
                : "text-[var(--color-text-secondary)]"
            )}
          >
            <span className="truncate max-w-[120px]">{tab.label}</span>
            {tab.closeable && (
              <span
                onClick={(e) => { e.stopPropagation(); closeTab(tab.id); }}
                className="ml-1 p-0.5 rounded hover:bg-[var(--color-surface-4)] opacity-0 group-hover:opacity-100"
                style={{ opacity: activeTabId === tab.id ? 0.7 : 0 }}
                onMouseEnter={(e) => { (e.target as HTMLElement).style.opacity = "1"; }}
                onMouseLeave={(e) => { (e.target as HTMLElement).style.opacity = activeTabId === tab.id ? "0.7" : "0"; }}
              >
                <X size={12} />
              </span>
            )}
          </button>
        ))}
      </div>

      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button className="flex items-center justify-center w-9 h-9 text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)] hover:bg-[var(--color-surface-3)]">
            <Plus size={16} />
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-48">
          {availableTabs.map((tab) => (
            <DropdownMenuItem key={tab.type} onClick={() => openTab(tab.type)}>
              {tab.label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
    </div>
  );
}
