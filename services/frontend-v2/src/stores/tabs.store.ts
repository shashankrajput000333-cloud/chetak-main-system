import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { Tab } from "@/types/ui";
import { TabType, TAB_REGISTRY } from "@/lib/constants";

interface TabsState {
  tabs: Tab[];
  activeTabId: string;
  openTab: (type: TabType, params?: Record<string, unknown>) => void;
  closeTab: (id: string) => void;
  setActiveTab: (id: string) => void;
  reorderTabs: (tabs: Tab[]) => void;
  closeOtherTabs: (id: string) => void;
  closeTabsToRight: (id: string) => void;
}

function makeTabId(type: TabType, params?: Record<string, unknown>): string {
  if (type === TabType.StrategyDetail && params?.strategyId) {
    return `${type}:${params.strategyId}`;
  }
  return type;
}

const defaultTabs: Tab[] = [
  {
    id: TabType.Dashboard,
    type: TabType.Dashboard,
    label: TAB_REGISTRY[TabType.Dashboard].label,
    icon: TAB_REGISTRY[TabType.Dashboard].icon,
    closeable: false,
  },
];

export const useTabsStore = create<TabsState>()(
  persist(
    (set, get) => ({
      tabs: defaultTabs,
      activeTabId: TabType.Dashboard,

      openTab: (type, params) => {
        const id = makeTabId(type, params);
        const existing = get().tabs.find((t) => t.id === id);
        if (existing) {
          set({ activeTabId: id });
          return;
        }
        const meta = TAB_REGISTRY[type];
        const label = type === TabType.StrategyDetail && params?.strategyName
          ? String(params.strategyName)
          : meta.label;
        const newTab: Tab = {
          id,
          type,
          label,
          icon: meta.icon,
          closeable: meta.closeable,
          params,
        };
        set((state) => ({
          tabs: [...state.tabs, newTab],
          activeTabId: id,
        }));
      },

      closeTab: (id) => {
        const { tabs, activeTabId } = get();
        const tab = tabs.find((t) => t.id === id);
        if (!tab?.closeable) return;
        const newTabs = tabs.filter((t) => t.id !== id);
        const newActive = activeTabId === id
          ? newTabs[Math.max(0, tabs.findIndex((t) => t.id === id) - 1)]?.id ?? TabType.Dashboard
          : activeTabId;
        set({ tabs: newTabs, activeTabId: newActive });
      },

      setActiveTab: (id) => set({ activeTabId: id }),

      reorderTabs: (tabs) => set({ tabs }),

      closeOtherTabs: (id) => {
        set((state) => ({
          tabs: state.tabs.filter((t) => t.id === id || !t.closeable),
          activeTabId: id,
        }));
      },

      closeTabsToRight: (id) => {
        set((state) => {
          const idx = state.tabs.findIndex((t) => t.id === id);
          return {
            tabs: state.tabs.filter((t, i) => i <= idx || !t.closeable),
            activeTabId: id,
          };
        });
      },
    }),
    {
      name: "chetak-v2-tabs",
      partialize: (state) => ({
        tabs: state.tabs,
        activeTabId: state.activeTabId,
      }),
    }
  )
);
