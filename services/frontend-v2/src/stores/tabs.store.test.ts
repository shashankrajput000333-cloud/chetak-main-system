import { describe, it, expect, beforeEach } from "vitest";
import { useTabsStore } from "./tabs.store";
import { TabType } from "@/lib/constants";

describe("TabsStore", () => {
  beforeEach(() => {
    useTabsStore.setState({
      tabs: [
        {
          id: TabType.Dashboard,
          type: TabType.Dashboard,
          label: "Dashboard",
          icon: "LayoutDashboard",
          closeable: false,
        },
      ],
      activeTabId: TabType.Dashboard,
    });
  });

  it("should have Dashboard tab by default", () => {
    const state = useTabsStore.getState();
    expect(state.tabs).toHaveLength(1);
    expect(state.tabs[0].type).toBe(TabType.Dashboard);
    expect(state.activeTabId).toBe(TabType.Dashboard);
  });

  it("should open a new tab and set it active", () => {
    useTabsStore.getState().openTab(TabType.Strategies);
    const state = useTabsStore.getState();
    expect(state.tabs).toHaveLength(2);
    expect(state.activeTabId).toBe(TabType.Strategies);
  });

  it("should not duplicate tabs — activates existing", () => {
    useTabsStore.getState().openTab(TabType.Strategies);
    useTabsStore.getState().openTab(TabType.Risk);
    useTabsStore.getState().openTab(TabType.Strategies); // duplicate
    const state = useTabsStore.getState();
    expect(state.tabs).toHaveLength(3);
    expect(state.activeTabId).toBe(TabType.Strategies);
  });

  it("should close a closeable tab", () => {
    useTabsStore.getState().openTab(TabType.Risk);
    useTabsStore.getState().closeTab(TabType.Risk);
    const state = useTabsStore.getState();
    expect(state.tabs).toHaveLength(1);
    expect(state.activeTabId).toBe(TabType.Dashboard);
  });

  it("should not close Dashboard tab (not closeable)", () => {
    useTabsStore.getState().closeTab(TabType.Dashboard);
    const state = useTabsStore.getState();
    expect(state.tabs).toHaveLength(1);
  });

  it("should open strategy detail tab with params", () => {
    useTabsStore.getState().openTab(TabType.StrategyDetail, {
      strategyId: "abc123",
      strategyName: "EMA Cross",
    });
    const state = useTabsStore.getState();
    expect(state.tabs).toHaveLength(2);
    expect(state.tabs[1].id).toBe("strategy-detail:abc123");
    expect(state.tabs[1].label).toBe("EMA Cross");
  });

  it("should close other tabs", () => {
    useTabsStore.getState().openTab(TabType.Strategies);
    useTabsStore.getState().openTab(TabType.Risk);
    useTabsStore.getState().openTab(TabType.Activity);
    useTabsStore.getState().closeOtherTabs(TabType.Risk);
    const state = useTabsStore.getState();
    // Dashboard (not closeable) + Risk
    expect(state.tabs).toHaveLength(2);
    expect(state.activeTabId).toBe(TabType.Risk);
  });

  it("should close tabs to the right", () => {
    useTabsStore.getState().openTab(TabType.Strategies);
    useTabsStore.getState().openTab(TabType.Risk);
    useTabsStore.getState().openTab(TabType.Activity);
    useTabsStore.getState().closeTabsToRight(TabType.Strategies);
    const state = useTabsStore.getState();
    expect(state.tabs).toHaveLength(2); // Dashboard + Strategies
  });
});
