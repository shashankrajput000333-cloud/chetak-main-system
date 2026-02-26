/**
 * Workspace Selector — dropdown to switch between saved dashboard layouts.
 * Built-in presets + user-saved custom workspaces.
 */
import { useState } from "react";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogFooter,
} from "@/components/ui/dialog";
import { Save, Layout } from "lucide-react";
import { useUIStore } from "@/stores/uiStore";

const STORAGE_KEY = "chetak-workspaces";
const MAX_CUSTOM_WORKSPACES = 10;

export interface Workspace {
  name: string;
  builtin: boolean;
}

const BUILTIN_WORKSPACES: Workspace[] = [
  { name: "default", builtin: true },
  { name: "trading", builtin: true },
  { name: "analytics", builtin: true },
  { name: "compact", builtin: true },
];

function getCustomWorkspaces(): string[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as string[]) : [];
  } catch {
    return [];
  }
}

function saveCustomWorkspace(name: string): void {
  const existing = getCustomWorkspaces();
  if (!existing.includes(name)) {
    const updated = [...existing, name].slice(-MAX_CUSTOM_WORKSPACES);
    localStorage.setItem(STORAGE_KEY, JSON.stringify(updated));
  }
}

interface WorkspaceSelectorProps {
  onWorkspaceChange: (name: string) => void;
  onSaveCurrent: (name: string) => void;
}

export function WorkspaceSelector({
  onWorkspaceChange,
  onSaveCurrent,
}: WorkspaceSelectorProps) {
  const activeWorkspace = useUIStore((s) => s.activeWorkspace);
  const setActiveWorkspace = useUIStore((s) => s.setActiveWorkspace);
  const [saveDialogOpen, setSaveDialogOpen] = useState(false);
  const [newName, setNewName] = useState("");

  const customWorkspaces = getCustomWorkspaces();
  const allWorkspaces: Workspace[] = [
    ...BUILTIN_WORKSPACES,
    ...customWorkspaces.map((name) => ({ name, builtin: false })),
  ];

  const handleChange = (name: string) => {
    setActiveWorkspace(name);
    onWorkspaceChange(name);
  };

  const handleSave = () => {
    const trimmed = newName.trim().toLowerCase();
    if (!trimmed || BUILTIN_WORKSPACES.some((w) => w.name === trimmed)) return;
    saveCustomWorkspace(trimmed);
    onSaveCurrent(trimmed);
    setActiveWorkspace(trimmed);
    setSaveDialogOpen(false);
    setNewName("");
  };

  return (
    <div className="flex items-center gap-1.5">
      <Layout className="h-3.5 w-3.5 text-muted-foreground" />
      <Select value={activeWorkspace} onValueChange={handleChange}>
        <SelectTrigger className="h-7 w-32 text-xs">
          <SelectValue placeholder="Workspace" />
        </SelectTrigger>
        <SelectContent>
          {allWorkspaces.map((ws) => (
            <SelectItem key={ws.name} value={ws.name} className="text-xs">
              {ws.name.charAt(0).toUpperCase() + ws.name.slice(1)}
              {!ws.builtin && " *"}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>

      <Button
        variant="ghost"
        size="icon"
        className="h-7 w-7"
        onClick={() => setSaveDialogOpen(true)}
        title="Save current layout"
      >
        <Save className="h-3.5 w-3.5" />
      </Button>

      <Dialog open={saveDialogOpen} onOpenChange={setSaveDialogOpen}>
        <DialogContent className="max-w-xs">
          <DialogHeader>
            <DialogTitle>Save Workspace</DialogTitle>
          </DialogHeader>
          <Input
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Workspace name"
            className="text-sm"
            onKeyDown={(e) => e.key === "Enter" && handleSave()}
          />
          <DialogFooter>
            <Button size="sm" onClick={handleSave} disabled={!newName.trim()}>
              Save
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
