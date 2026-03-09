import { useCallback } from "react";
import { useTabsStore } from "@/stores/tabs.store";
import { TabType } from "@/lib/constants";

export function useTab() {
  const openTab = useTabsStore((s) => s.openTab);
  const closeTab = useTabsStore((s) => s.closeTab);
  const setActiveTab = useTabsStore((s) => s.setActiveTab);

  const openStrategy = useCallback(
    (strategyId: string, strategyName?: string) => {
      openTab(TabType.StrategyDetail, { strategyId, strategyName });
    },
    [openTab]
  );

  return { openTab, closeTab, setActiveTab, openStrategy };
}
