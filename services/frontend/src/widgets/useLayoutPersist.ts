import { useCallback, useState } from "react";
import type { Layout, LayoutItem } from "react-grid-layout";
import { getWidget } from "./widget-registry";
import { WORKSPACE_PRESETS } from "./presets";

const STORAGE_KEY_PREFIX = "chetak:layout:";

/**
 * Load layouts from localStorage for a given workspace.
 */
function loadLayouts(workspaceId: string): LayoutItem[] | null {
  try {
    const stored = localStorage.getItem(`${STORAGE_KEY_PREFIX}${workspaceId}`);
    if (stored) {
      return JSON.parse(stored) as LayoutItem[];
    }
  } catch {
    // Corrupted data — will fall back to defaults
  }
  return null;
}

/**
 * Save layouts to localStorage for a given workspace.
 */
function saveLayouts(workspaceId: string, layouts: Layout): void {
  try {
    localStorage.setItem(
      `${STORAGE_KEY_PREFIX}${workspaceId}`,
      JSON.stringify(layouts),
    );
  } catch {
    // localStorage full or unavailable — silently ignore
  }
}

/**
 * Generate default layout from workspace preset widget list and widget registry defaults.
 */
function generateDefaultLayout(workspaceId: string): LayoutItem[] {
  const preset =
    WORKSPACE_PRESETS[workspaceId as keyof typeof WORKSPACE_PRESETS];
  if (!preset) return [];

  const layout: LayoutItem[] = [];
  let y = 0;
  let x = 0;
  const cols = 12;

  for (const widgetId of preset.widgets) {
    const reg = getWidget(widgetId);
    const w = reg?.defaultSize?.w ?? 4;
    const h = reg?.defaultSize?.h ?? 3;
    const minW = reg?.minSize?.w;
    const minH = reg?.minSize?.h;

    // Auto-position: fill left-to-right, wrap rows
    if (x + w > cols) {
      x = 0;
      y += h;
    }

    layout.push({
      i: widgetId,
      x,
      y,
      w,
      h,
      ...(minW !== undefined ? { minW } : {}),
      ...(minH !== undefined ? { minH } : {}),
    });

    x += w;
  }

  return layout;
}

/**
 * useLayoutPersist — Manage widget layouts with localStorage persistence.
 *
 * @param workspaceId - ID of the workspace preset (e.g. "trading", "analytics")
 * @returns { layouts, onLayoutChange, resetLayout }
 */
export function useLayoutPersist(workspaceId: string) {
  const [layouts, setLayouts] = useState<LayoutItem[]>(() => {
    return loadLayouts(workspaceId) ?? generateDefaultLayout(workspaceId);
  });

  const onLayoutChange = useCallback(
    (newLayout: Layout) => {
      // Layout is readonly LayoutItem[] — copy to mutable for state
      const mutable = [...newLayout];
      setLayouts(mutable);
      saveLayouts(workspaceId, newLayout);
    },
    [workspaceId],
  );

  const resetLayout = useCallback(() => {
    const defaults = generateDefaultLayout(workspaceId);
    setLayouts(defaults);
    saveLayouts(workspaceId, defaults);
  }, [workspaceId]);

  return { layouts, onLayoutChange, resetLayout };
}
