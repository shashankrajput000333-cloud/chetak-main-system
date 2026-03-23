import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";
import { WORKSPACE_PRESETS, type WorkspacePreset } from "./presets";

interface WorkspaceContextValue {
  /** Current active workspace ID */
  activeWorkspace: string;
  /** Current preset config */
  preset: WorkspacePreset;
  /** Switch to a different workspace */
  setWorkspace: (id: string) => void;
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null);

const STORAGE_KEY = "chetak:active-workspace";

function loadActiveWorkspace(): string {
  try {
    return localStorage.getItem(STORAGE_KEY) ?? "trading";
  } catch {
    return "trading";
  }
}

function saveActiveWorkspace(id: string): void {
  try {
    localStorage.setItem(STORAGE_KEY, id);
  } catch {
    // Silently ignore
  }
}

/**
 * WorkspaceProvider — Manages active workspace, keyboard shortcuts (Ctrl+1-6).
 */
export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [activeWorkspace, setActiveWorkspace] = useState(loadActiveWorkspace);

  const setWorkspace = useCallback((id: string) => {
    if (WORKSPACE_PRESETS[id]) {
      setActiveWorkspace(id);
      saveActiveWorkspace(id);
    }
  }, []);

  // Keyboard shortcuts: Ctrl+1-6
  useEffect(() => {
    const presetKeys = Object.keys(WORKSPACE_PRESETS);

    function handleKeyDown(e: KeyboardEvent) {
      if (!e.ctrlKey && !e.metaKey) return;

      const digit = parseInt(e.key, 10);
      if (digit >= 1 && digit <= presetKeys.length) {
        e.preventDefault();
        setWorkspace(presetKeys[digit - 1]);
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [setWorkspace]);

  const preset =
    WORKSPACE_PRESETS[activeWorkspace] ?? WORKSPACE_PRESETS.trading;

  return (
    <WorkspaceContext.Provider
      value={{ activeWorkspace, preset, setWorkspace }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}

/**
 * Hook to access the current workspace context.
 */
export function useWorkspace(): WorkspaceContextValue {
  const ctx = useContext(WorkspaceContext);
  if (!ctx) {
    throw new Error("useWorkspace must be used within WorkspaceProvider");
  }
  return ctx;
}
